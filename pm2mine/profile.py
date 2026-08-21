"""Look at an export and decide whether anything can be mined from it.

This module is allowed to refuse. A table holding one row per case and a single
`status` column has already written over its own history, and no amount of
analysis will bring the earlier steps back. Saying so is more useful than
producing a confident number from nothing.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from pm2mine.tables import read_table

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
UPDATED_NAME_HINTS = ("updated", "modified", "changed", "last_")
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


def _name_matches(name: str, hints) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in hints)


def _as_datetime(values: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(values, errors="coerce", format="mixed")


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


def _detect_layout(columns, row_count: int, case_column, timestamps) -> str:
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
    return "wide" if len(timestamps) >= 2 else "snapshot"


def profile_file(
    path: str | Path,
    sheet: str | None = None,
    encoding: str = "utf-8",
) -> FileProfile:
    """Read an export and describe every column in it."""
    frame = read_table(path, sheet=sheet, encoding=encoding)
    row_count = int(len(frame))

    columns = tuple(
        _profile_column(str(name), frame[name], row_count) for name in frame.columns
    )
    timestamps = tuple(column.name for column in columns if column.kind == "datetime")
    case_candidates = _rank_case_columns(columns, row_count)
    case_column = case_candidates[0] if case_candidates else None
    activity_candidates = _rank_activity_columns(columns, case_column)

    layout = _detect_layout(columns, row_count, case_column, timestamps)
    distinct_cases = (
        next(column.distinct_count for column in columns if column.name == case_column)
        if case_column
        else 0
    )

    return FileProfile(
        path=str(path),
        row_count=row_count,
        columns=columns,
        detected_layout=layout,
        case_column_candidates=case_candidates,
        activity_column_candidates=activity_candidates,
        timestamp_column_candidates=timestamps,
        rows_per_case=(row_count / distinct_cases) if distinct_cases else None,
    )


def _snapshot_reasons(profile: FileProfile) -> tuple[tuple[str, ...], tuple[str, ...]]:
    has_status = any(
        column.kind == "categorical" and _name_matches(column.name, STATUS_NAME_HINTS)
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
            "This file holds one row per case and only one date column. One dated "
            "point per case is not a sequence, so there is no order to work out.",
        )

    guidance = (
        "Keep the history instead of replacing it: write a new row every time a "
        "case changes status, rather than editing the row in place.",
        "Or add one dated column per step to this same table — a date the quote "
        "went out, a date the work finished — and the shape becomes minable.",
        "Many trackers already keep this. Look for an export named history, audit "
        "log, activity, or status changes, and use that file instead.",
        "Starting from today still works. A few months of properly recorded "
        "history is enough to run this again.",
    )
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
                "If dates are genuinely not recorded, start recording them. A date "
                "per step is the minimum.",
            )
        else:
            reasons = (
                "Could not tell which column identifies one case. Every row looks "
                "either unique or identical, so there is nothing to group by.",
            )
            guidance = (
                "Point at the column holding the job number, ticket number, or "
                "order number by hand in shape.case_column.",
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
            f"Only {profile.row_count} rows. Enough to check the plumbing, not "
            "enough to trust a median."
        )

    return Readiness("ready", layout, notes=tuple(notes))
