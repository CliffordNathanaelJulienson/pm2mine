from datetime import datetime

import pytest

from pm2mine.worktime import WorkCalendar

# 2026-03-02 is a Monday.
MONDAY = datetime(2026, 3, 2)
TUESDAY = datetime(2026, 3, 3)
THURSDAY = datetime(2026, 3, 5)
FRIDAY = datetime(2026, 3, 6)
NEXT_MONDAY = datetime(2026, 3, 9)


def at(day, hour, minute=0):
    return day.replace(hour=hour, minute=minute)


@pytest.fixture
def office():
    return WorkCalendar(
        working_days=("mon", "tue", "wed", "thu", "fri"),
        working_hours=("09:00", "17:00"),
    )


def test_a_gap_inside_one_working_day_is_measured_directly(office):
    assert office.duration_hours(at(MONDAY, 10), at(MONDAY, 12)) == 2.0


def test_time_before_opening_does_not_count(office):
    assert office.duration_hours(at(MONDAY, 7), at(MONDAY, 10)) == 1.0


def test_time_after_closing_does_not_count(office):
    assert office.duration_hours(at(MONDAY, 16), at(MONDAY, 22)) == 1.0


def test_an_overnight_gap_skips_the_night(office):
    assert office.duration_hours(at(TUESDAY, 16), at(datetime(2026, 3, 4), 10)) == 2.0


def test_a_weekend_gap_skips_the_weekend(office):
    assert office.duration_hours(at(FRIDAY, 16), at(NEXT_MONDAY, 10)) == 2.0


def test_a_holiday_is_skipped_like_a_weekend():
    office = WorkCalendar(
        working_days=("mon", "tue", "wed", "thu", "fri"),
        working_hours=("09:00", "17:00"),
        holidays=("2026-03-06",),
    )
    assert office.duration_hours(at(THURSDAY, 16), at(NEXT_MONDAY, 10)) == 2.0


def test_a_saturday_counts_when_the_shop_opens_on_saturdays():
    shop = WorkCalendar(
        working_days=("tue", "wed", "thu", "fri", "sat"),
        working_hours=("10:00", "18:00"),
    )
    saturday = datetime(2026, 3, 7)
    assert shop.duration_hours(at(FRIDAY, 17), at(saturday, 11)) == 2.0


def test_an_end_before_its_start_is_zero_not_negative(office):
    assert office.duration_hours(at(MONDAY, 12), at(MONDAY, 10)) == 0.0


def test_wall_clock_counts_the_weekend(office):
    wall = WorkCalendar(
        working_days=office.working_days,
        working_hours=office.working_hours,
        basis="wall_clock",
    )
    assert wall.duration_hours(at(FRIDAY, 16), at(NEXT_MONDAY, 10)) == 66.0


def test_day_granularity_counts_working_days(office):
    daily = WorkCalendar(
        working_days=office.working_days,
        working_hours=office.working_hours,
        granularity="day",
    )
    assert daily.duration_days(FRIDAY, NEXT_MONDAY) == 1
    assert daily.duration_days(MONDAY, MONDAY) == 0
    assert daily.duration_days(MONDAY, NEXT_MONDAY) == 5


def test_duration_in_days_divides_by_the_length_of_a_working_day(office):
    assert office.duration_days(at(MONDAY, 9), at(TUESDAY, 13)) == 1.5


def test_a_missing_timestamp_gives_no_duration(office):
    assert office.duration_hours(None, at(MONDAY, 10)) != office.duration_hours(
        at(MONDAY, 9), at(MONDAY, 10)
    )
    import math
    assert math.isnan(office.duration_hours(None, at(MONDAY, 10)))


def test_the_calendar_is_built_from_a_config():
    from pm2mine.config import build_config

    config = build_config({
        "process": {"name": "Bike repair jobs"},
        "source": {"path": "exports/repairs.csv"},
        "shape": {"layout": "long", "case_column": "ticket_id",
                  "activity_column": "event", "timestamp_column": "event_time"},
        "activities": {"canonical": ["Bike dropped off", "Repair done"]},
        "calendar": {"working_days": ["tue", "wed", "thu", "fri", "sat"],
                     "working_hours": ["10:00", "18:00"]},
        "timestamps": {"granularity": "minute"},
    })
    calendar = WorkCalendar.from_config(config)

    assert calendar.working_days == ("tue", "wed", "thu", "fri", "sat")
    assert calendar.hours_per_day == 8.0
    assert calendar.basis == "business"


NIGHTS = WorkCalendar(
    working_days=("mon", "tue", "wed", "thu", "fri"),
    working_hours=("22:00", "06:00"),
)


def test_a_night_shift_runs_past_midnight():
    assert NIGHTS.hours_per_day == 8.0
    assert NIGHTS.duration_hours(at(MONDAY, 23), at(TUESDAY, 5)) == 6.0


def test_the_day_between_two_night_shifts_does_not_count():
    assert NIGHTS.duration_hours(at(TUESDAY, 5), at(TUESDAY, 23)) == 2.0


def test_a_shift_that_starts_on_friday_still_counts_on_saturday_morning():
    saturday = datetime(2026, 3, 7)

    assert NIGHTS.duration_hours(at(saturday, 1), at(saturday, 23)) == 5.0


def test_moments_outside_working_time_are_recognised(office):
    assert office.is_open(at(MONDAY, 17)) is True
    assert office.is_open(at(MONDAY, 20)) is False
    assert office.is_open(at(datetime(2026, 3, 7), 10)) is False
    assert NIGHTS.is_open(at(TUESDAY, 3)) is True
