"""Turn an export into an event log: one row per thing that happened.

Every row dropped here is counted in `LogQuality`, so the report can say what
is missing from its numbers and why.
"""

from __future__ import annotations

import difflib
import hashlib
import hmac
from dataclasses import dataclass, field

import pandas as pd

from pm2mine.dates import parse_timestamps
from pm2mine.tables import DataError, read_table

CORE_COLUMNS = ("case_id", "activity", "timestamp")
UNRANKED = 10_000


@dataclass(frozen=True)
class LogQuality:
    """What the export gave up on the way to becoming an event log."""

    rows_read: int = 0
    events_kept: int = 0
    rows_missing_case: int = 0
    rows_missing_timestamp: int = 0
    rows_dropped_by_config: int = 0
    duplicate_rows: int = 0
    milestones_not_reached: int = 0
    unknown_activities: tuple[str, ...] = ()
    cases_outside_window: int = 0
    incomplete_cases: int = 0
    excluded_incomplete_cases: int = 0
    date_note: str | None = None
    missing_attributes: tuple[str, ...] = ()

    def concerns(self) -> tuple[str, ...]:
        """Everything worth putting in front of the user, in plain words."""
        notes = []
        if self.date_note:
            notes.append(self.date_note)
        if self.missing_attributes:
            notes.append(
                "These columns are listed in privacy.carry_attributes but are not in "
                "the export: " + ", ".join(self.missing_attributes) + "."
            )
        if self.rows_missing_case:
            notes.append(
                f"{self.rows_missing_case} rows had no case id and were dropped. "
                "They cannot belong to any case."
            )
        if self.rows_missing_timestamp:
            notes.append(
                f"{self.rows_missing_timestamp} rows had no readable timestamp and "
                "were dropped."
            )
        if self.duplicate_rows:
            notes.append(
                f"{self.duplicate_rows} rows repeated a case, activity and timestamp "
                "exactly. They were counted once. If your process really can do the "
                "same step twice in one day, some of those were real."
            )
        if self.unknown_activities:
            notes.append(
                "Activities in the data that the config does not list: "
                + ", ".join(self.unknown_activities)
                + ". They were kept. Add them to activities.canonical, map them with "
                "an alias, or drop them."
            )
        if self.cases_outside_window:
            notes.append(
                f"{self.cases_outside_window} cases started outside the reporting "
                "window and were left out."
            )
        return tuple(notes)


@dataclass
class EventLog:
    events: pd.DataFrame
    quality: LogQuality = field(default_factory=LogQuality)
    timezone: str | None = None

    @property
    def event_count(self) -> int:
        return int(len(self.events))

    @property
    def case_count(self) -> int:
        return int(self.events["case_id"].nunique()) if self.event_count else 0

    @property
    def activities(self) -> tuple[str, ...]:
        if not self.event_count:
            return ()
        return tuple(sorted(self.events["activity"].unique()))

    def traces(self) -> dict[str, tuple[str, ...]]:
        """Each case's activities, in the order they happened."""
        if not self.event_count:
            return {}
        grouped = self.events.groupby("case_id", sort=False)["activity"]
        return {case: tuple(steps) for case, steps in grouped}

    def case_frame(self) -> pd.DataFrame:
        """One row per case: when it started, when it last moved, whether it ended."""
        if not self.event_count:
            return pd.DataFrame(
                columns=["case_id", "started", "ended", "events", "complete"]
            )
        grouped = self.events.groupby("case_id", sort=False)
        frame = grouped.agg(
            started=("timestamp", "min"),
            ended=("timestamp", "max"),
            events=("activity", "size"),
            complete=("case_complete", "first"),
        ).reset_index()
        return frame

    def complete_cases(self) -> tuple[str, ...]:
        frame = self.case_frame()
        return tuple(frame.loc[frame["complete"], "case_id"])

    def incomplete_cases(self) -> tuple[str, ...]:
        frame = self.case_frame()
        return tuple(frame.loc[~frame["complete"], "case_id"])


def check_columns(config, columns) -> None:
    """Stop when the config names a column the export does not have."""
    shape = config.shape
    needed = [shape.case_column]
    if shape.layout == "wide":
        needed += list(shape.milestone_columns)
    else:
        needed += [shape.activity_column, shape.timestamp_column]

    columns = [str(name) for name in columns]
    problems = []
    for name in needed:
        if name in columns:
            continue
        close = difflib.get_close_matches(str(name), columns, n=1)
        problems.append(
            f"'{name}'" + (f" (did you mean '{close[0]}'?)" if close else "")
        )
    if problems:
        raise DataError(
            "The config names columns this export does not have: "
            f"{', '.join(problems)}. The export has: {', '.join(columns)}."
        )


def _reshape_wide(frame: pd.DataFrame, config, carried) -> tuple[pd.DataFrame, int]:
    milestones = config.shape.milestone_columns
    present = list(milestones)
    identifiers = [config.shape.case_column] + [
        name for name in carried if name in frame.columns
    ]

    melted = frame.melt(
        id_vars=identifiers,
        value_vars=present,
        var_name="_milestone",
        value_name="timestamp",
    )
    melted["activity"] = melted["_milestone"].map(milestones)
    # Declaration order in the config is the only source order a wide file has.
    order = {column: index for index, column in enumerate(present)}
    melted["_source_order"] = melted["_milestone"].map(order)

    not_reached = int(melted["timestamp"].isna().sum())
    melted = melted[melted["timestamp"].notna()]
    return melted.drop(columns=["_milestone"]), not_reached


def _reshape_long(frame: pd.DataFrame, config, carried) -> pd.DataFrame:
    # Built from only the columns needed, because an export can have its own
    # column called case_id or timestamp that means something else.
    shape = config.shape
    working = pd.DataFrame({
        shape.case_column: frame[shape.case_column],
        "activity": frame[shape.activity_column],
        "timestamp": frame[shape.timestamp_column],
        "_source_order": range(len(frame)),
    })
    for name in carried:
        if name in frame.columns and name not in working.columns:
            working[name] = frame[name]
    return working


def _tie_key(frame: pd.DataFrame, config) -> pd.Series:
    rule = config.timestamps.tie_break
    if rule == "alphabetical":
        return frame["activity"].astype(str)
    if rule == "normative_order" and config.normative is not None:
        rank = {}
        for position, step in enumerate(config.normative.flow):
            for name in step.activities:
                rank.setdefault(name, position)
        return frame["activity"].map(rank).fillna(UNRANKED).astype(int)
    return frame["_source_order"].astype(int)


def _hash_case(value: str, key: str) -> str:
    """Replace a case id with a code nobody can work back without the key.

    A plain hash is not enough: T-0001 to T-9999 can all be hashed in a second
    and compared.
    """
    return hmac.new(
        key.encode("utf-8"), str(value).encode("utf-8"), hashlib.sha256
    ).hexdigest()[:12]


def build_event_log(config, frame: pd.DataFrame | None = None) -> EventLog:
    """Build an event log from an export, following the config exactly."""
    if frame is None:
        frame = read_table(
            config.source.path,
            sheet=config.source.sheet,
            encoding=config.source.encoding,
        )

    rows_read = int(len(frame))
    carried = [name for name in config.privacy.carry_attributes]
    empty = pd.DataFrame(
        columns=list(CORE_COLUMNS) + carried + ["case_complete"]
    )

    if rows_read == 0:
        return EventLog(empty, LogQuality(rows_read=0), config.timestamps.timezone)

    check_columns(config, frame.columns)

    if config.shape.layout == "wide":
        working, not_reached = _reshape_wide(frame, config, carried)
    else:
        working, not_reached = _reshape_long(frame, config, carried), 0

    working = working.rename(columns={config.shape.case_column: "case_id"})
    working["activity"] = working["activity"].astype("string").str.strip()

    aliases = config.activities.aliases
    if aliases:
        working["activity"] = working["activity"].replace(aliases)

    dropped_by_config = 0
    if config.activities.drop:
        removing = working["activity"].isin(list(config.activities.drop))
        dropped_by_config = int(removing.sum())
        working = working[~removing]

    known = set(config.activities.canonical)
    unknown = tuple(
        sorted(set(working["activity"].dropna().unique()) - known)
    ) if known else ()

    missing_case = int(working["case_id"].isna().sum())
    working = working[working["case_id"].notna()]

    working["timestamp"], date_note = parse_timestamps(
        working["timestamp"], config.timestamps.format, config.timestamps.timezone
    )
    missing_timestamp = int(working["timestamp"].isna().sum())
    working = working[working["timestamp"].notna()]

    before = len(working)
    working = working.drop_duplicates(subset=["case_id", "activity", "timestamp"])
    duplicates = before - len(working)

    working["_tie"] = _tie_key(working, config)
    working = working.sort_values(
        ["case_id", "timestamp", "_tie"], kind="stable"
    ).reset_index(drop=True)

    outside_window = 0
    if config.cases.window and len(working):
        opens, closes = (pd.Timestamp(day) for day in config.cases.window)
        starts = working.groupby("case_id")["timestamp"].transform("min")
        inside = (starts >= opens) & (starts < closes + pd.Timedelta(days=1))
        outside_window = int(working.loc[~inside, "case_id"].nunique())
        working = working[inside]

    end_states = set(config.cases.end_states)
    if len(working):
        last_activity = working.groupby("case_id")["activity"].transform("last")
        working["case_complete"] = (
            last_activity.isin(end_states) if end_states else True
        )
    else:
        working["case_complete"] = pd.Series(dtype=bool)

    incomplete = int(
        working.loc[~working["case_complete"], "case_id"].nunique()
    ) if len(working) else 0

    excluded = 0
    if config.cases.incomplete == "exclude" and len(working):
        excluded = incomplete
        working = working[working["case_complete"]]

    if config.privacy.hash_case_ids and len(working):
        if not config.privacy.hash_key:
            raise DataError("privacy.hash_case_ids needs a privacy.hash_key.")
        working["case_id"] = working["case_id"].map(
            lambda value: _hash_case(value, config.privacy.hash_key)
        )

    keep = list(CORE_COLUMNS) + [
        name for name in carried if name in working.columns
    ] + ["case_complete"]
    events = working[keep].reset_index(drop=True)

    quality = LogQuality(
        rows_read=rows_read,
        events_kept=int(len(events)),
        rows_missing_case=missing_case,
        rows_missing_timestamp=missing_timestamp,
        rows_dropped_by_config=dropped_by_config,
        duplicate_rows=duplicates,
        milestones_not_reached=not_reached,
        unknown_activities=unknown,
        cases_outside_window=outside_window,
        incomplete_cases=incomplete,
        excluded_incomplete_cases=excluded,
        date_note=date_note,
        missing_attributes=tuple(
            name for name in carried if name not in frame.columns
        ),
    )
    return EventLog(events, quality, config.timestamps.timezone)
