"""Measure how long things take, and say where the time actually goes.

Two orderings of the same numbers, because they answer different questions. The
slowest step is the one with the worst median. The step worth fixing is usually
the one holding the most total time, even if each wait is short.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd


@dataclass(frozen=True)
class Stat:
    """A summary of one set of durations, in hours."""

    count: int = 0
    median: float = math.nan
    mean: float = math.nan
    p90: float = math.nan
    total: float = 0.0
    enough: bool = False

    @classmethod
    def over(cls, values, min_sample: int) -> "Stat":
        series = pd.Series(list(values), dtype="float64").dropna()
        if series.empty:
            return cls()
        return cls(
            count=int(series.size),
            median=float(series.median()),
            mean=float(series.mean()),
            p90=float(series.quantile(0.9)),
            total=float(series.sum()),
            enough=bool(series.size >= min_sample),
        )


@dataclass(frozen=True)
class Transition:
    source: str
    target: str
    stat: Stat

    @property
    def pair(self) -> tuple[str, str]:
        return (self.source, self.target)


@dataclass(frozen=True)
class Performance:
    case_duration: Stat = field(default_factory=Stat)
    transitions: tuple[Transition, ...] = ()
    activity_wait: dict[str, Stat] = field(default_factory=dict)
    open_cases: int = 0
    includes_open: bool = False
    events_outside_hours: int = 0
    min_sample: int = 20
    basis: str = "business"
    unit: str = "hours"

    def transition(self, source: str, target: str) -> Transition:
        for candidate in self.transitions:
            if candidate.pair == (source, target):
                return candidate
        raise KeyError(f"no transition from '{source}' to '{target}' in this log")

    def bottlenecks(self, limit: int = 5) -> tuple[Transition, ...]:
        """Steps holding the most total time, worst first."""
        ranked = sorted(self.transitions, key=lambda item: -item.stat.total)
        return tuple(ranked[:limit])

    def bottlenecks_by_median(self, limit: int = 5) -> tuple[Transition, ...]:
        """Steps that take longest each time they happen, worst first."""
        ranked = sorted(
            (item for item in self.transitions if item.stat.count),
            key=lambda item: -item.stat.median,
        )
        return tuple(ranked[:limit])


def _transition_durations(events, calendar) -> dict[tuple[str, str], list[float]]:
    durations: dict[tuple[str, str], list[float]] = {}
    if not len(events):
        return durations

    for _, case in events.groupby("case_id", sort=False):
        steps = list(zip(case["activity"], case["timestamp"]))
        for (source, began), (target, ended) in zip(steps, steps[1:]):
            durations.setdefault((source, target), []).append(
                calendar.duration_hours(began, ended)
            )
    return durations


def measure(
    log, calendar, min_sample: int = 20, include_open: bool = False
) -> Performance:
    """Summarise durations across an event log using the given calendar.

    Unfinished cases are left out of every figure unless `include_open` is set.
    """
    if not log.event_count:
        return Performance(
            min_sample=min_sample, basis=calendar.basis, includes_open=include_open
        )

    events = log.events
    if not include_open:
        events = events[events["case_complete"].astype(bool)]
    durations = _transition_durations(events, calendar)
    transitions = tuple(
        Transition(source, target, Stat.over(values, min_sample))
        for (source, target), values in sorted(durations.items())
    )

    waits: dict[str, list[float]] = {}
    for (source, _), values in durations.items():
        waits.setdefault(source, []).extend(values)
    activity_wait = {
        activity: Stat.over(values, min_sample)
        for activity, values in sorted(waits.items())
    }

    cases = log.case_frame()
    measured = cases if include_open else cases[cases["complete"]]
    case_hours = [
        calendar.duration_hours(row.started, row.ended)
        for row in measured.itertuples()
    ]

    return Performance(
        case_duration=Stat.over(case_hours, min_sample),
        transitions=transitions,
        activity_wait=activity_wait,
        open_cases=int((~cases["complete"].astype(bool)).sum()),
        includes_open=include_open,
        events_outside_hours=sum(
            not calendar.is_open(moment) for moment in log.events["timestamp"]
        ),
        min_sample=min_sample,
        basis=calendar.basis,
    )
