"""Measure how long something took, in the hours a business actually works.

Wall-clock arithmetic on a Monday-to-Friday operation reports weekends as delay,
which inflates every duration and points at a problem nobody can fix. The
default here is business time. Wall clock stays available for processes that
genuinely run around the clock.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HOURS_IN_A_FULL_DAY = 24.0


def _as_naive(moment):
    """Drop the zone, keeping wall time.

    Timestamps are converted to the configured zone when the log is built, so by
    the time durations are measured everything is already in one local clock.
    """
    if moment is None:
        return None
    if isinstance(moment, datetime):
        return moment.replace(tzinfo=None) if moment.tzinfo else moment
    if isinstance(moment, date):
        return datetime(moment.year, moment.month, moment.day)
    try:
        if moment != moment:  # NaT and NaN are the only values unequal to themselves
            return None
    except TypeError:
        return None
    return None


@dataclass(frozen=True)
class WorkCalendar:
    working_days: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri")
    working_hours: tuple[str, str] = ("09:00", "17:00")
    holidays: tuple[str, ...] = ()
    basis: str = "business"
    granularity: str = "minute"

    @classmethod
    def from_config(cls, config) -> "WorkCalendar":
        return cls(
            working_days=tuple(str(day).lower() for day in config.calendar.working_days),
            working_hours=tuple(config.calendar.working_hours),
            holidays=tuple(str(day) for day in config.calendar.holidays),
            basis=config.calendar.duration_basis,
            granularity=config.timestamps.granularity,
        )

    @property
    def opens(self) -> time:
        return time.fromisoformat(self.working_hours[0])

    @property
    def closes(self) -> time:
        return time.fromisoformat(self.working_hours[1])

    @property
    def hours_per_day(self) -> float:
        if self.basis == "wall_clock":
            return HOURS_IN_A_FULL_DAY
        opens, closes = self.opens, self.closes
        return (
            (closes.hour * 60 + closes.minute) - (opens.hour * 60 + opens.minute)
        ) / 60

    @property
    def _holiday_dates(self) -> set[date]:
        return {date.fromisoformat(day) for day in self.holidays}

    def is_working_day(self, day: date) -> bool:
        if DAY_NAMES[day.weekday()] not in self.working_days:
            return False
        return day not in self._holiday_dates

    def working_days_between(self, start, end) -> int:
        """Count working days after `start`'s day, up to and including `end`'s."""
        start, end = _as_naive(start), _as_naive(end)
        if start is None or end is None or end <= start:
            return 0

        holidays = self._holiday_dates
        count = 0
        day = start.date() + timedelta(days=1)
        while day <= end.date():
            if DAY_NAMES[day.weekday()] in self.working_days and day not in holidays:
                count += 1
            day += timedelta(days=1)
        return count

    def duration_hours(self, start, end) -> float:
        """Working hours between two moments. NaN when either is missing."""
        start, end = _as_naive(start), _as_naive(end)
        if start is None or end is None:
            return math.nan
        if end <= start:
            return 0.0

        if self.basis == "wall_clock":
            return (end - start).total_seconds() / 3600
        if self.granularity == "day":
            return self.working_days_between(start, end) * self.hours_per_day

        opens, closes = self.opens, self.closes
        holidays = self._holiday_dates
        seconds = 0.0
        day = start.date()
        while day <= end.date():
            if DAY_NAMES[day.weekday()] in self.working_days and day not in holidays:
                begins = max(start, datetime.combine(day, opens))
                finishes = min(end, datetime.combine(day, closes))
                if finishes > begins:
                    seconds += (finishes - begins).total_seconds()
            day += timedelta(days=1)
        return seconds / 3600

    def duration_days(self, start, end) -> float:
        """The same gap expressed in working days."""
        if self.granularity == "day" and self.basis != "wall_clock":
            return float(self.working_days_between(start, end))
        hours = self.duration_hours(start, end)
        return hours / self.hours_per_day if self.hours_per_day else math.nan
