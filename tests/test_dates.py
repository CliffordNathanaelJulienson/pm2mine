import pandas as pd
import pytest

from pm2mine.dates import parse_timestamps
from pm2mine.tables import DataError


def read(*values, **options):
    parsed, note = parse_timestamps(pd.Series(values, dtype="object"), **options)
    return [None if pd.isna(day) else str(day)[:16] for day in parsed], note


def test_one_clear_date_settles_the_order_for_the_whole_column():
    assert read("03/02/2026", "13/02/2026") == (["2026-02-03 00:00", "2026-02-13 00:00"], None)
    assert read("03/02/2026", "02/13/2026") == (["2026-03-02 00:00", "2026-02-13 00:00"], None)


def test_dates_that_could_be_either_are_read_month_first_with_a_note():
    days, note = read("03/02/2026", "04/05/2026")

    assert days == ["2026-03-02 00:00", "2026-04-05 00:00"]
    assert "'03/02/2026'" in note


def test_the_order_can_be_set_by_hand():
    assert read("03/02/2026", date_format="day_first") == (["2026-02-03 00:00"], None)


def test_a_date_that_does_not_fit_the_chosen_order_is_dropped_not_swapped():
    days, _ = read("03/02/2026", "02/13/2026", date_format="day_first")

    assert days == ["2026-02-03 00:00", None]


def test_a_column_with_both_orders_is_refused():
    with pytest.raises(DataError, match="mixes two date orders"):
        read("13/02/2026", "02/13/2026")


def test_year_first_dates_are_left_alone():
    assert read("2026-03-02", "2026-03-13 09:15") == (["2026-03-02 00:00", "2026-03-13 09:15"], None)


def test_dashes_in_a_date_are_not_read_as_an_offset():
    assert read("13-02-2026 09:00") == (["2026-02-13 09:00"], None)


def test_a_written_pattern_is_followed():
    assert read("20260302", "nonsense", date_format="%Y%m%d") == (["2026-03-02 00:00", None], None)


def test_offsets_across_a_clock_change_land_on_one_local_clock():
    days, _ = read("2026-03-02T09:00:00-05:00", "2026-03-12T09:00:00-04:00",
                   timezone="America/Toronto")

    assert days == ["2026-03-02 09:00", "2026-03-12 09:00"]


def test_changing_offsets_need_a_time_zone():
    with pytest.raises(DataError, match="timestamps.timezone"):
        read("2026-03-02T09:00:00-05:00", "2026-03-12T09:00:00-04:00")


def test_a_single_offset_keeps_the_time_as_written():
    assert read("2026-03-02T09:00:00-03:30", "2026-03-03T10:00:00-03:30")[0] == [
        "2026-03-02 09:00", "2026-03-03 10:00"]


def test_utc_times_are_moved_to_the_local_clock():
    assert read("2026-03-02T14:00:00Z", timezone="America/Toronto")[0] == ["2026-03-02 09:00"]


def test_blanks_stay_blank():
    assert read(None, "", "2026-03-02")[0] == [None, None, "2026-03-02 00:00"]
