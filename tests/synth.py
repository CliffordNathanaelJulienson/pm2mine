"""Generate event logs whose answers are known before the analysis runs.

Nothing here comes from a real process. Each log is built to contain a specific
bottleneck, a specific rework rate and a specific number of deviating cases, so
a test can ask whether the analysis finds what was put there.

Every timestamp lands on a weekday inside working hours, and every gap is a
whole number of working hours, so business-time arithmetic gives exact answers
rather than nearly-right ones.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import pandas as pd

WEEKEND = (5, 6)
OPENS = 9
DROPPED = "Bike dropped off"
ESTIMATED = "Estimate given"
REPAIRED = "Repair done"
PICKED_UP = "Customer picked up"
HAPPY_PATH = (DROPPED, ESTIMATED, REPAIRED, PICKED_UP)


def next_weekday(day: datetime) -> datetime:
    day += timedelta(days=1)
    while day.weekday() in WEEKEND:
        day += timedelta(days=1)
    return day


def add_working_days(moment: datetime, days: int) -> datetime:
    for _ in range(days):
        moment = next_weekday(moment)
    return moment


@dataclass(frozen=True)
class GroundTruth:
    """What was planted, for a test to compare the analysis against."""

    case_count: int
    happy_path: tuple[str, ...] = HAPPY_PATH
    bottleneck: tuple[str, str] = (ESTIMATED, REPAIRED)
    bottleneck_hours: float = 24.0
    quick_step_hours: float = 2.0
    case_hours: float = 28.0
    rework_activity: str = REPAIRED
    rework_cases: int = 0
    deviating_cases: int = 0
    unfinished_cases: int = 0
    finished_cases: int = 0
    activities: tuple[str, ...] = field(default=HAPPY_PATH)


def generate_repair_log(
    cases: int = 120,
    # Coprime intervals, so the three planted groups stay separate instead of
    # one swallowing another.
    rework_every: int = 10,
    deviate_every: int = 13,
    unfinished_every: int = 17,
    first_day: datetime = datetime(2026, 3, 2, OPENS),
) -> tuple[pd.DataFrame, GroundTruth]:
    """A bike repair log with a slow step, some rework and some skipped steps.

    - every case waits two working hours to be estimated
    - every case then waits three working days to be repaired: the bottleneck
    - one case in `rework_every` is estimated and repaired a second time
    - one in `deviate_every` skips the estimate entirely
    - one in `unfinished_every` is still waiting when the export was taken
    """
    rows = []
    day = first_day
    rework_cases = deviating = unfinished = 0

    for index in range(cases):
        case_id = f"T-{index:04d}"
        reworked = index % rework_every == 0
        deviates = index % deviate_every == 0 and not reworked
        unfinished_case = (
            index % unfinished_every == 0 and not reworked and not deviates
        )

        moment = day
        steps = [(DROPPED, moment)]

        if not deviates:
            moment = moment + timedelta(hours=2)
            steps.append((ESTIMATED, moment))

        if not unfinished_case:
            moment = add_working_days(moment, 3)
            steps.append((REPAIRED, moment))

            if reworked:
                moment = moment + timedelta(hours=2)
                steps.append((ESTIMATED, moment))
                moment = add_working_days(moment, 3)
                steps.append((REPAIRED, moment))

            moment = moment + timedelta(hours=2)
            steps.append((PICKED_UP, moment))

        rework_cases += reworked
        deviating += deviates
        unfinished += unfinished_case

        rows.extend(
            {"ticket_id": case_id, "event": activity,
             "event_time": when.strftime("%Y-%m-%d %H:%M")}
            for activity, when in steps
        )
        day = next_weekday(day)

    truth = GroundTruth(
        case_count=cases,
        rework_cases=rework_cases,
        deviating_cases=deviating,
        unfinished_cases=unfinished,
        finished_cases=cases - unfinished,
    )
    return pd.DataFrame(rows), truth
