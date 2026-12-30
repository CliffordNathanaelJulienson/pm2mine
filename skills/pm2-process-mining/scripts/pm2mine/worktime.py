"""Measure how long something took, in the hours a business actually works.

Counting every hour would report nights and weekends as delay in a business that
is closed then, so the default is business time. Wall clock is there for work that
runs around the clock.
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
    def crosses_midnight(self) -> bool:
        return self.closes <= self.opens

    def _shift(self, day: date) -> tuple[datetime, datetime]:
        """When the shift that starts on `day` opens and closes."""
        closing_day = day + timedelta(days=1) if self.crosses_midnight else day
        return datetime.combine(day, self.opens), datetime.combine(
            closing_day, self.closes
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
        minutes = (closes.hour * 60 + closes.minute) - (
            opens.hour * 60 + opens.minute
        )
        # A shift from 22:00 to 06:00 comes out as -16 hours before this.
        return (minutes % (24 * 60)) / 60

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

        holidays = self._holiday_dates
        seconds = 0.0
        # Start a day early, because a night shift that began yesterday may
        # still be running. A shift belongs to the day it starts on.
        day = start.date() - timedelta(days=1)
        while day <= end.date():
            if DAY_NAMES[day.weekday()] in self.working_days and day not in holidays:
                shift_opens, shift_closes = self._shift(day)
                begins = max(start, shift_opens)
                finishes = min(end, shift_closes)
                if finishes > begins:
                    seconds += (finishes - begins).total_seconds()
            day += timedelta(days=1)
        return seconds / 3600

    def is_open(self, moment) -> bool:
        """Whether `moment` falls inside working time, both ends included."""
        moment = _as_naive(moment)
        if moment is None or self.basis == "wall_clock":
            return True
        if self.granularity == "day":
            return self.is_working_day(moment.date())
        for day in (moment.date() - timedelta(days=1), moment.date()):
            if self.is_working_day(day):
                opens, closes = self._shift(day)
                if opens <= moment <= closes:
                    return True
        return False

    def duration_days(self, start, end) -> float:
        """The same gap expressed in working days."""
        if self.granularity == "day" and self.basis != "wall_clock":
            return float(self.working_days_between(start, end))
        hours = self.duration_hours(start, end)
        return hours / self.hours_per_day if self.hours_per_day else math.nan
