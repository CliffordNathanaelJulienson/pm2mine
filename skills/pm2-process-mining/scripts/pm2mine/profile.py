"""Look at an export and decide whether anything can be mined from it.

This module is allowed to refuse. A table with one row per case and a `status`
column has written over its own history, so the earlier steps cannot be
recovered from it.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from pm2mine.dates import parse_timestamps
from pm2mine.tables import DataError, read_table

# A separator alone is not enough: pandas will happily read a ticket number
# like "T-1" as a date. Insist on something date shaped.
DATE_SHAPE = re.compile(
    r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}"
    r"|\d{1,2}:\d{2}"
    r"|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*\d{1,4}"
    r"|\d{1,2}\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
    re.IGNORECASE,
)
CASE_NAME_HINTS = ("case", "id", "ticket", "job", "order", "number", "no", "ref",
                   "key", "invoice", "claim")
ACTIVITY_NAME_HINTS = ("activity", "event", "status", "stage", "step", "state",
                       "action", "task", "milestone", "phase")
STATUS_NAME_HINTS = ("status", "state", "stage", "phase")
# These dates move every time the row is edited, so they are not a step.
UPDATED_NAME_HINTS = ("updated", "modified", "changed", "last")
# These dates say when something should happen, which may never have happened.
PLANNED_NAME_HINTS = ("due", "deadline", "expected", "planned", "target", "eta")
# An id built from one of these numbers the rows of a log, not the cases in it.
ROW_ID_HINTS = ("event", "log", "row", "history", "activity", "transition",
                "audit", "change")
MIN_PARSE_RATIO = 0.8
ROWS_PER_CASE_FOR_LONG = 1.2


@dataclass(frozen=True)
class ColumnProfile:
    name: str
    kind: str
    non_null: int
    null_fraction: float
    distinct_count: int
    examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileProfile:
    path: str
    row_count: int
    columns: tuple[ColumnProfile, ...]
    detected_layout: str
    case_column_candidates: tuple[str, ...] = ()
    activity_column_candidates: tuple[str, ...] = ()
    timestamp_column_candidates: tuple[str, ...] = ()
    rows_per_case: float | None = None
    step_date_columns: tuple[str, ...] = ()
    other_case_columns: tuple[str, ...] = ()

    def column(self, name: str) -> ColumnProfile:
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(f"no column named '{name}' in {self.path}")

    def kinds(self, kind: str) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns if column.kind == kind)


@dataclass(frozen=True)
class Readiness:
    verdict: str
    layout: str
    reasons: tuple[str, ...] = ()
    guidance: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.verdict == "ready"


def _words(name: str) -> set[str]:
    """`lastUpdated_at` becomes last, updated, at."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)
    return set(re.findall(r"[a-z]+|[0-9]+", spaced.lower()))


def _name_matches(name: str, hints) -> bool:
    """Short hints must be whole words, or `no` would match `notes`."""
    lowered = name.lower()
    return bool(_words(name) & set(hints)) or any(
        hint in lowered for hint in hints if len(hint) > 4
    )


def _is_step_date(name: str) -> bool:
    return not _name_matches(name, UPDATED_NAME_HINTS + PLANNED_NAME_HINTS)


def _as_datetime(values: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(values, errors="coerce", format="mixed", utc=True)


def _looks_dated(values: pd.Series) -> bool:
    """Guard against reading bare numbers, such as job 1001, as years."""
    sample = values.head(50).astype(str)
    if sample.empty:
        return False
    marked = sample.apply(lambda text: bool(DATE_SHAPE.search(text)))
    return marked.mean() >= MIN_PARSE_RATIO


def _is_numeric(values: pd.Series) -> bool:
    converted = pd.to_numeric(values, errors="coerce")
    return converted.notna().mean() >= MIN_PARSE_RATIO


def _classify(values: pd.Series, row_count: int) -> str:
    present = values.dropna()
    if present.empty:
        return "empty"

    if _looks_dated(present) and _as_datetime(present).notna().mean() >= MIN_PARSE_RATIO:
        return "datetime"

    distinct = present.nunique()
    if _is_numeric(present):
        return "numeric"
    if distinct / len(present) >= 0.9:
        return "identifier"
    if distinct <= max(20, row_count * 0.05):
        return "categorical"
    return "text"


def _profile_column(name: str, values: pd.Series, row_count: int) -> ColumnProfile:
    present = values.dropna()
    return ColumnProfile(
        name=name,
        kind=_classify(values, row_count),
        non_null=int(present.size),
        null_fraction=float(1 - present.size / row_count) if row_count else 1.0,
        distinct_count=int(present.nunique()),
        examples=tuple(str(value) for value in present.head(3)),
    )


def _numbers_the_rows(column, columns, row_count: int) -> bool:
    """Spot an `event_id` that is unique because it counts events, not cases."""
    if column.distinct_count != row_count or not _words(column.name) & set(ROW_ID_HINTS):
        return False
    has_activity = any(
        _name_matches(other.name, ACTIVITY_NAME_HINTS)
        and other.kind in ("categorical", "text")
        for other in columns
        if other.name != column.name
    )
    return has_activity and bool(_repeating_ids(columns, row_count))


def _repeating_ids(columns, row_count: int) -> tuple[str, ...]:
    return tuple(
        column.name
        for column in columns
        if column.kind != "datetime"
        and column.distinct_count > 1
        and row_count / column.distinct_count >= ROWS_PER_CASE_FOR_LONG
        and _name_matches(column.name, CASE_NAME_HINTS)
        and not _name_matches(column.name, ACTIVITY_NAME_HINTS)
    )


def _rank_case_columns(columns, row_count: int) -> tuple[str, ...]:
    scored = []
    for column in columns:
        if column.kind in ("datetime", "empty") or column.distinct_count < 2:
            continue
        score = column.distinct_count / row_count if row_count else 0
        if _name_matches(column.name, CASE_NAME_HINTS):
            score += 1.0
        if column.kind in ("identifier", "numeric"):
            score += 0.2
        if _numbers_the_rows(column, columns, row_count):
            score -= 2.0
        scored.append((score, column.name))
    return tuple(name for _, name in sorted(scored, reverse=True))


def _rank_activity_columns(columns, case_column: str | None) -> tuple[str, ...]:
    scored = []
    for column in columns:
        if column.name == case_column or column.kind not in ("categorical", "text"):
            continue
        if column.distinct_count < 2 or column.distinct_count > 50:
            continue
        score = 0.0
        if _name_matches(column.name, ACTIVITY_NAME_HINTS):
            score += 1.0
        scored.append((score, column.name))
    return tuple(name for _, name in sorted(scored, reverse=True))


def _detect_layout(columns, row_count: int, case_column, timestamps, steps) -> str:
    if row_count == 0:
        return "empty"
    if not timestamps or case_column is None:
        return "unknown"

    distinct_cases = next(
        column.distinct_count for column in columns if column.name == case_column
    )
    rows_per_case = row_count / distinct_cases if distinct_cases else 0

    if rows_per_case >= ROWS_PER_CASE_FOR_LONG:
        return "long"
    return "wide" if len(steps) >= 2 else "snapshot"


def _readable_dates(frame: pd.DataFrame, names, config) -> set[str]:
    """Which of the config's date columns read as dates, using its own format."""
    readable = set()
    for name in names:
        present = frame[name].dropna()
        if present.empty:
            continue
        parsed, _ = parse_timestamps(
            present, config.timestamps.format, config.timestamps.timezone
        )
        if parsed.notna().mean() >= MIN_PARSE_RATIO:
            readable.add(name)
    return readable


def profile_file(
    path: str | Path,
    sheet: str | None = None,
    encoding: str = "utf-8",
    case_column: str | None = None,
) -> FileProfile:
    """Read an export and describe every column in it.

    `case_column` replaces the guess about which column identifies a case.
    """
    frame = read_table(path, sheet=sheet, encoding=encoding)
    if case_column and case_column not in frame.columns:
        raise DataError(
            f"There is no column named '{case_column}'. This file has: "
            f"{', '.join(frame.columns)}."
        )
    return profile_frame(frame, path, case_column=case_column)


def profile_for_config(frame: pd.DataFrame, config) -> FileProfile:
    """Describe an export using the columns and dates the config names."""
    shape = config.shape
    named = (
        list(shape.milestone_columns)
        if shape.layout == "wide"
        else [shape.timestamp_column]
    )
    return profile_frame(
        frame,
        config.source.path,
        case_column=shape.case_column,
        dates=(named, _readable_dates(frame, named, config)),
        layout=shape.layout,
    )


def profile_frame(
    frame: pd.DataFrame,
    path: str | Path,
    case_column: str | None = None,
    dates: tuple[list[str], set[str]] | None = None,
    layout: str | None = None,
) -> FileProfile:
    row_count = int(len(frame))

    columns = tuple(
        _profile_column(str(name), frame[name], row_count) for name in frame.columns
    )
    if dates is None:
        timestamps = tuple(
            column.name for column in columns if column.kind == "datetime"
        )
    else:
        named, readable = dates
        columns = tuple(
            replace(column, kind="datetime") if column.name in readable else column
            for column in columns
        )
        timestamps = tuple(name for name in named if name in readable)
    steps = tuple(name for name in timestamps if _is_step_date(name))

    case_candidates = _rank_case_columns(columns, row_count)
    if case_column:
        case_candidates = (case_column,) + tuple(
            name for name in case_candidates if name != case_column
        )
    case_column = case_candidates[0] if case_candidates else None
    activity_candidates = _rank_activity_columns(columns, case_column)

    if layout == "wide" and row_count and timestamps:
        detected = "wide" if len(steps) >= 2 else "snapshot"
    else:
        detected = _detect_layout(columns, row_count, case_column, timestamps, steps)
        if layout == "long" and detected == "wide":
            detected = "snapshot"
    distinct_cases = (
        next(column.distinct_count for column in columns if column.name == case_column)
        if case_column
        else 0
    )

    return FileProfile(
        path=str(path),
        row_count=row_count,
        columns=columns,
        detected_layout=detected,
        case_column_candidates=case_candidates,
        activity_column_candidates=activity_candidates,
        timestamp_column_candidates=timestamps,
        rows_per_case=(row_count / distinct_cases) if distinct_cases else None,
        step_date_columns=steps,
        other_case_columns=tuple(
            name
            for name in _repeating_ids(columns, row_count)
            if name != case_column
        ),
    )


def _snapshot_reasons(profile: FileProfile) -> tuple[tuple[str, ...], tuple[str, ...]]:
    has_status = any(
        column.kind in ("categorical", "text") and _name_matches(column.name, STATUS_NAME_HINTS)
        for column in profile.columns
    )
    has_updated = any(
        column.kind == "datetime" and _name_matches(column.name, UPDATED_NAME_HINTS)
        for column in profile.columns
    )

    if has_status:
        overwritten = (
            "This file holds one row per case with a status column. Each time a "
            "case moved on, its status was overwritten, so the earlier steps are "
            "gone. What is left is where every case stands today, not how it got "
            "there."
        )
        if has_updated:
            overwritten += (
                " The 'last updated' date tells you when the most recent change "
                "happened, not when any of the earlier ones did."
            )
        reasons = (overwritten,)
    else:
        reasons = (
            "This file holds one row per case and only one date that marks a step. "
            "One date per case is not a sequence, so there is no order to work out.",
        )

    guidance = (
        "Keep the history instead of replacing it: write a new row every time a "
        "case changes status, rather than editing the row in place.",
        "Or add one dated column per step to this same table, such as the date it "
        "was requested, the date it was approved and the date it was finished.",
        "Many trackers already keep this. Look for an export named history, audit "
        "log, activity, or status changes, and use that file instead.",
        "Starting from today still works. A few months of recorded history is "
        "enough to run this again.",
    )
    if profile.other_case_columns:
        name = profile.other_case_columns[0]
        guidance = (
            f"If '{name}' is the column that identifies one case, this file may be "
            f"fine. Say so with --case-column {name}, or with shape.case_column in "
            "the config, and run it again.",
        ) + guidance
    return reasons, guidance


def assess_readiness(profile: FileProfile) -> Readiness:
    """Decide whether this file can be mined, and say why when it cannot."""
    layout = profile.detected_layout

    if layout == "empty":
        return Readiness(
            verdict="unusable",
            layout=layout,
            reasons=("The file has no rows in it.",),
            guidance=("Check that the export finished, and that any date filter on "
                      "it was not set to an empty range.",),
        )

    if layout == "unknown":
        if not profile.timestamp_column_candidates:
            reasons = (
                "No column in this file reads as a date or a timestamp. Process "
                "mining needs to know when things happened, and without that there "
                "is nothing to put in order.",
            )
            guidance = (
                "If a date is buried in a text column, export it as its own column.",
                "If dates are not recorded, start recording them. A date "
                "per step is the minimum.",
            )
        else:
            reasons = (
                "Could not tell which column identifies one case, so there is "
                "nothing to group the rows by.",
            )
            guidance = (
                "Name the column holding the case number yourself, with "
                "--case-column here or shape.case_column in the config.",
            )
        return Readiness("unusable", layout, reasons, guidance)

    if layout == "snapshot":
        reasons, guidance = _snapshot_reasons(profile)
        return Readiness("unusable", layout, reasons, guidance)

    notes = []
    thin = [
        column.name
        for column in profile.columns
        if column.kind == "datetime" and column.null_fraction > 0.5
    ]
    if thin:
        notes.append(
            "Mostly empty date columns: " + ", ".join(thin) + ". That usually means "
            "the step is rare, or that cases are still in flight."
        )
    if profile.row_count < 50:
        notes.append(
            f"Only {profile.row_count} rows. That is enough to check that "
            "everything runs, but too few to trust a typical time."
        )
    if layout == "wide" and len(profile.step_date_columns) == 2:
        notes.append(
            "Only two dates per case, so this can tell you the total time between "
            "them and nothing about the steps in the middle."
        )

    return Readiness("ready", layout, notes=tuple(notes))
