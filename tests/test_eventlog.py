import hashlib

import pandas as pd
import pytest

from pm2mine.config import build_config
from pm2mine.eventlog import build_event_log
from pm2mine.tables import DataError

BASE = {
    "process": {"name": "Bike repair jobs"},
    "source": {"path": "exports/repairs.csv"},
    "shape": {
        "layout": "long",
        "case_column": "ticket_id",
        "activity_column": "event",
        "timestamp_column": "event_time",
    },
    "activities": {
        "canonical": ["Bike dropped off", "Estimate given", "Parts ordered",
                      "Repair done", "Customer picked up"],
    },
    "cases": {"end_states": ["Customer picked up"]},
}


def make_config(**overrides):
    import copy

    raw = copy.deepcopy(BASE)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(raw.get(key), dict):
            raw[key] = {**raw[key], **value}
        else:
            raw[key] = value
    return build_config(raw)


def long_frame(rows):
    return pd.DataFrame(rows, columns=["ticket_id", "event", "event_time"])


FINISHED = [
    ("T-1", "Bike dropped off", "2026-03-02 09:00"),
    ("T-1", "Estimate given", "2026-03-02 14:00"),
    ("T-1", "Repair done", "2026-03-03 11:00"),
    ("T-1", "Customer picked up", "2026-03-03 16:00"),
]
STILL_OPEN = [
    ("T-2", "Bike dropped off", "2026-03-04 09:00"),
    ("T-2", "Estimate given", "2026-03-04 15:00"),
]


def test_a_long_export_becomes_an_event_log():
    log = build_event_log(make_config(), long_frame(FINISHED + STILL_OPEN))

    assert log.event_count == 6
    assert log.case_count == 2
    assert list(log.events.columns[:3]) == ["case_id", "activity", "timestamp"]
    assert log.traces()["T-1"] == (
        "Bike dropped off", "Estimate given", "Repair done", "Customer picked up",
    )


def test_a_wide_export_is_unpivoted_into_events():
    frame = pd.DataFrame([
        {"ticket_id": "T-1", "dropped_at": "2026-03-02", "repaired_at": "2026-03-04"},
        {"ticket_id": "T-2", "dropped_at": "2026-03-03", "repaired_at": None},
    ])
    config = make_config(shape={
        "layout": "wide", "activity_column": None, "timestamp_column": None,
        "milestone_columns": {"dropped_at": "Bike dropped off",
                              "repaired_at": "Repair done"},
    })

    log = build_event_log(config, frame)

    assert log.event_count == 3
    assert log.traces()["T-1"] == ("Bike dropped off", "Repair done")
    assert log.traces()["T-2"] == ("Bike dropped off",)
    assert log.quality.milestones_not_reached == 1


def test_aliases_are_folded_into_canonical_names():
    frame = long_frame([("T-1", "bike dropped off", "2026-03-02 09:00")])
    config = make_config(activities={
        "aliases": {"bike dropped off": "Bike dropped off"},
    })

    log = build_event_log(config, frame)

    assert log.traces()["T-1"] == ("Bike dropped off",)


def test_dropped_activities_are_removed_and_counted():
    frame = long_frame(FINISHED + [("T-1", "Note added", "2026-03-02 10:00")])
    config = make_config(activities={"drop": ["Note added"]})

    log = build_event_log(config, frame)

    assert log.event_count == 4
    assert log.quality.rows_dropped_by_config == 1


def test_an_activity_nobody_declared_is_kept_and_reported():
    frame = long_frame(FINISHED + [("T-1", "Frame welded", "2026-03-02 10:00")])

    log = build_event_log(make_config(), frame)

    assert log.event_count == 5
    assert log.quality.unknown_activities == ("Frame welded",)


def test_rows_without_a_timestamp_are_dropped_and_counted():
    frame = long_frame(FINISHED + [("T-1", "Parts ordered", None)])

    log = build_event_log(make_config(), frame)

    assert log.event_count == 4
    assert log.quality.rows_missing_timestamp == 1


def test_rows_without_a_case_id_are_dropped_and_counted():
    frame = long_frame(FINISHED + [(None, "Parts ordered", "2026-03-02 10:00")])

    log = build_event_log(make_config(), frame)

    assert log.event_count == 4
    assert log.quality.rows_missing_case == 1


def test_the_same_event_logged_twice_is_collapsed():
    frame = long_frame(FINISHED + [("T-1", "Repair done", "2026-03-03 11:00")])

    log = build_event_log(make_config(), frame)

    assert log.event_count == 4
    assert log.quality.duplicate_rows == 1


def test_events_sharing_a_timestamp_are_ordered_by_the_stated_flow():
    frame = long_frame([
        ("T-1", "Repair done", "2026-03-02"),
        ("T-1", "Bike dropped off", "2026-03-02"),
        ("T-1", "Estimate given", "2026-03-02"),
    ])
    config = make_config(
        timestamps={"tie_break": "normative_order", "granularity": "day"},
        normative_flow=["Bike dropped off", "Estimate given", "Repair done"],
    )

    log = build_event_log(config, frame)

    assert log.traces()["T-1"] == ("Bike dropped off", "Estimate given", "Repair done")


def test_events_sharing_a_timestamp_can_be_ordered_alphabetically():
    frame = long_frame([
        ("T-1", "Repair done", "2026-03-02"),
        ("T-1", "Bike dropped off", "2026-03-02"),
    ])
    config = make_config(timestamps={"tie_break": "alphabetical", "granularity": "day"})

    log = build_event_log(config, frame)

    assert log.traces()["T-1"] == ("Bike dropped off", "Repair done")


def test_a_case_that_has_not_reached_an_end_state_is_flagged():
    log = build_event_log(make_config(), long_frame(FINISHED + STILL_OPEN))

    assert log.complete_cases() == ("T-1",)
    assert log.incomplete_cases() == ("T-2",)
    assert log.quality.incomplete_cases == 1


def test_incomplete_cases_can_be_excluded_entirely():
    config = make_config(cases={"incomplete": "exclude"})

    log = build_event_log(config, long_frame(FINISHED + STILL_OPEN))

    assert log.case_count == 1
    assert log.incomplete_cases() == ()


def test_a_case_window_keeps_cases_that_started_inside_it():
    config = make_config(cases={"window": ["2026-03-01", "2026-03-03"]})

    log = build_event_log(config, long_frame(FINISHED + STILL_OPEN))

    assert log.case_count == 1
    assert "T-1" in log.traces()


def test_case_ids_can_be_hashed_consistently():
    config = make_config(privacy={"hash_case_ids": True, "hash_key": "a long phrase"})

    log = build_event_log(config, long_frame(FINISHED))
    again = build_event_log(config, long_frame(FINISHED))

    assert "T-1" not in log.traces()
    assert list(log.traces()) == list(again.traces())


def test_a_hashed_id_cannot_be_found_by_hashing_every_likely_id():
    config = make_config(privacy={"hash_case_ids": True, "hash_key": "a long phrase"})
    guess = hashlib.sha256(b"T-1").hexdigest()[:12]

    assert guess not in build_event_log(config, long_frame(FINISHED)).traces()


def test_the_last_day_of_the_window_ends_at_midnight():
    config = make_config(cases={"window": ["2026-03-01", "2026-03-31"]})
    frame = long_frame([("T-1", "Repair done", "2026-03-31 15:00"),
                        ("T-2", "Repair done", "2026-04-01")])

    assert list(build_event_log(config, frame).traces()) == ["T-1"]


def test_a_misspelt_column_stops_the_run_and_suggests_the_right_one():
    config = make_config(shape={
        "layout": "wide", "activity_column": None, "timestamp_column": None,
        "milestone_columns": {"dropped_at": "Bike dropped off",
                              "repaird_at": "Repair done"},
    })
    frame = pd.DataFrame([{"ticket_id": "T-1", "dropped_at": "2026-03-02",
                           "repaired_at": "2026-03-04"}])

    with pytest.raises(DataError, match="did you mean 'repaired_at'"):
        build_event_log(config, frame)


def test_an_export_with_its_own_case_id_column_does_not_clash():
    frame = long_frame(FINISHED).assign(case_id="internal", timestamp="nonsense")

    assert list(build_event_log(make_config(), frame).traces()) == ["T-1"]


def test_an_ambiguous_date_order_is_reported():
    frame = long_frame([("T-1", "Repair done", "03/02/2026")])

    assert "day first or month first" in " ".join(
        build_event_log(make_config(), frame).quality.concerns())


def test_carried_attributes_survive_onto_every_event():
    frame = pd.DataFrame([
        {"ticket_id": "T-1", "event": "Bike dropped off",
         "event_time": "2026-03-02 09:00", "bike_type": "road"},
        {"ticket_id": "T-1", "event": "Repair done",
         "event_time": "2026-03-03 09:00", "bike_type": "road"},
    ])
    config = make_config(privacy={"carry_attributes": ["bike_type"]})

    log = build_event_log(config, frame)

    assert set(log.events["bike_type"]) == {"road"}


def test_an_empty_result_is_reported_rather_than_crashing():
    log = build_event_log(make_config(), long_frame([]))

    assert log.event_count == 0
    assert log.case_count == 0
    assert log.traces() == {}
