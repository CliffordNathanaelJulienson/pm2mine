import pandas as pd
import pytest

from pm2mine.profile import assess_readiness, profile_file


def write_csv(tmp_path, name, rows):
    path = tmp_path / name
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


LONG_ROWS = [
    {"ticket_id": "T-1", "event": "Bike dropped off", "event_time": "2026-03-02 09:15"},
    {"ticket_id": "T-1", "event": "Estimate given", "event_time": "2026-03-02 14:40"},
    {"ticket_id": "T-1", "event": "Repair done", "event_time": "2026-03-04 11:05"},
    {"ticket_id": "T-2", "event": "Bike dropped off", "event_time": "2026-03-03 10:00"},
    {"ticket_id": "T-2", "event": "Estimate given", "event_time": "2026-03-03 16:20"},
    {"ticket_id": "T-3", "event": "Bike dropped off", "event_time": "2026-03-05 08:45"},
    {"ticket_id": "T-3", "event": "Estimate given", "event_time": "2026-03-05 12:10"},
    {"ticket_id": "T-3", "event": "Repair done", "event_time": "2026-03-06 09:30"},
]

WIDE_ROWS = [
    {"ticket_id": "T-1", "dropped_at": "2026-03-02", "estimated_at": "2026-03-02",
     "repaired_at": "2026-03-04", "bike_type": "road"},
    {"ticket_id": "T-2", "dropped_at": "2026-03-03", "estimated_at": "2026-03-03",
     "repaired_at": "", "bike_type": "hybrid"},
    {"ticket_id": "T-3", "dropped_at": "2026-03-05", "estimated_at": "2026-03-05",
     "repaired_at": "2026-03-06", "bike_type": "road"},
]

SNAPSHOT_ROWS = [
    {"ticket_id": "T-1", "status": "Repair done", "last_updated": "2026-03-04",
     "bike_type": "road"},
    {"ticket_id": "T-2", "status": "Estimate given", "last_updated": "2026-03-03",
     "bike_type": "hybrid"},
    {"ticket_id": "T-3", "status": "Repair done", "last_updated": "2026-03-06",
     "bike_type": "road"},
    {"ticket_id": "T-4", "status": "Bike dropped off", "last_updated": "2026-03-07",
     "bike_type": "road"},
]


def test_profiles_row_and_column_counts(tmp_path):
    profile = profile_file(write_csv(tmp_path, "long.csv", LONG_ROWS))

    assert profile.row_count == 8
    assert [column.name for column in profile.columns] == [
        "ticket_id", "event", "event_time",
    ]


def test_reads_column_kinds(tmp_path):
    profile = profile_file(write_csv(tmp_path, "long.csv", LONG_ROWS))

    assert profile.column("event_time").kind == "datetime"
    assert profile.column("event").kind == "categorical"
    assert profile.column("event").distinct_count == 3


def test_a_numeric_id_is_not_mistaken_for_a_date(tmp_path):
    rows = [dict(row, ticket_id=1000 + index) for index, row in enumerate(LONG_ROWS)]
    profile = profile_file(write_csv(tmp_path, "numeric.csv", rows))

    assert profile.column("ticket_id").kind != "datetime"


def test_one_row_per_event_reads_as_a_long_layout(tmp_path):
    profile = profile_file(write_csv(tmp_path, "long.csv", LONG_ROWS))

    assert profile.detected_layout == "long"
    assert profile.case_column_candidates[0] == "ticket_id"
    assert "event_time" in profile.timestamp_column_candidates
    assert "event" in profile.activity_column_candidates


def test_one_row_per_case_with_date_columns_reads_as_a_wide_layout(tmp_path):
    profile = profile_file(write_csv(tmp_path, "wide.csv", WIDE_ROWS))

    assert profile.detected_layout == "wide"
    assert set(profile.timestamp_column_candidates) == {
        "dropped_at", "estimated_at", "repaired_at",
    }


def test_a_status_snapshot_is_recognised(tmp_path):
    profile = profile_file(write_csv(tmp_path, "snapshot.csv", SNAPSHOT_ROWS))

    assert profile.detected_layout == "snapshot"


def test_a_status_snapshot_is_refused_with_guidance(tmp_path):
    readiness = assess_readiness(
        profile_file(write_csv(tmp_path, "snapshot.csv", SNAPSHOT_ROWS))
    )

    assert readiness.ok is False
    assert readiness.verdict == "unusable"
    assert any("overwrit" in reason.lower() for reason in readiness.reasons)
    assert readiness.guidance


def test_one_row_per_case_with_a_single_date_is_still_refused(tmp_path):
    rows = [{"ticket_id": row["ticket_id"], "dropped_at": row["dropped_at"]}
            for row in WIDE_ROWS]
    readiness = assess_readiness(profile_file(write_csv(tmp_path, "thin.csv", rows)))

    assert readiness.ok is False


def test_long_and_wide_layouts_are_ready(tmp_path):
    for name, rows in (("long.csv", LONG_ROWS), ("wide.csv", WIDE_ROWS)):
        readiness = assess_readiness(profile_file(write_csv(tmp_path, name, rows)))
        assert readiness.ok is True, f"{name}: {readiness.reasons}"


def test_a_file_with_no_rows_is_refused(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("ticket_id,event,event_time\n", encoding="utf-8")

    readiness = assess_readiness(profile_file(path))

    assert readiness.ok is False
    assert any("no rows" in reason.lower() for reason in readiness.reasons)


def test_a_file_with_no_dates_at_all_is_refused(tmp_path):
    rows = [{"ticket_id": "T-1", "event": "Repair done"},
            {"ticket_id": "T-1", "event": "Estimate given"},
            {"ticket_id": "T-2", "event": "Repair done"}]

    readiness = assess_readiness(profile_file(write_csv(tmp_path, "nodates.csv", rows)))

    assert readiness.ok is False
    assert any("timestamp" in reason.lower() or "date" in reason.lower()
               for reason in readiness.reasons)


def test_profiling_an_unreadable_path_raises_a_plain_message(tmp_path):
    with pytest.raises(FileNotFoundError):
        profile_file(tmp_path / "missing.csv")


def test_a_snapshot_with_a_created_date_is_still_a_snapshot(tmp_path):
    rows = [dict(row, created_at="2026-02-01", due_date="2026-04-01")
            for row in SNAPSHOT_ROWS]
    readiness = assess_readiness(profile_file(write_csv(tmp_path, "s.csv", rows)))

    assert readiness.ok is False
    assert readiness.layout == "snapshot"


@pytest.mark.parametrize("name", ["lastUpdated", "Last Updated", "date_modified"])
def test_a_last_change_date_is_recognised_however_it_is_written(tmp_path, name):
    rows = [{"ticket_id": f"T-{index}", "status": "Open",
             "created_at": "2026-02-01", name: "2026-03-01"} for index in range(5)]

    assert profile_file(write_csv(tmp_path, "s.csv", rows)).detected_layout == "snapshot"


def test_an_event_id_is_not_taken_for_the_case(tmp_path):
    rows = [dict(row, event_id=index) for index, row in enumerate(LONG_ROWS)]
    profile = profile_file(write_csv(tmp_path, "log.csv", rows))

    assert profile.case_column_candidates[0] == "ticket_id"
    assert assess_readiness(profile).ok is True


def test_a_wrong_guess_can_be_corrected_by_hand(tmp_path):
    rows = [dict(row, id=index) for index, row in enumerate(LONG_ROWS)]
    path = write_csv(tmp_path, "log.csv", rows)
    refused = assess_readiness(profile_file(path))

    assert refused.ok is False
    assert "--case-column ticket_id" in refused.guidance[0]
    assert assess_readiness(profile_file(path, case_column="ticket_id")).ok is True


def test_two_customers_with_the_same_ticket_table_are_still_refused(tmp_path):
    rows = [{"ticket_id": f"T-{index}", "customer_id": f"C-{index % 3}",
             "status": "Open", "created_at": "2026-03-01"} for index in range(12)]

    assert assess_readiness(profile_file(write_csv(tmp_path, "s.csv", rows))).ok is False


def test_times_across_a_clock_change_can_be_profiled(tmp_path):
    rows = [{"ticket_id": "T-1", "event": "Asked", "at": "2026-03-02T09:00:00-05:00"},
            {"ticket_id": "T-1", "event": "Done", "at": "2026-03-12T09:00:00-04:00"},
            {"ticket_id": "T-2", "event": "Asked", "at": "2026-03-13T09:00:00-04:00"}]

    assert assess_readiness(profile_file(write_csv(tmp_path, "s.csv", rows))).ok is True


def test_two_dates_per_case_comes_with_a_warning(tmp_path):
    rows = [{"ticket_id": f"T-{index}", "opened_at": "2026-03-01",
             "closed_at": "2026-03-05"} for index in range(5)]
    readiness = assess_readiness(profile_file(write_csv(tmp_path, "s.csv", rows)))

    assert readiness.ok is True
    assert any("Only two dates" in note for note in readiness.notes)
