import pandas as pd

from pm2mine.analysis import run
from tests.helpers import make_config

ROWS = [
    ("T-1", "Bike dropped off", "2026-03-02 09:00"),
    ("T-1", "Estimate given", "2026-03-02 11:00"),
    ("T-1", "Repair done", "2026-03-03 11:00"),
    ("T-1", "Customer picked up", "2026-03-03 15:00"),
    ("T-2", "Bike dropped off", "2026-03-03 09:00"),
    ("T-2", "Estimate given", "2026-03-03 11:00"),
]
FRAME = pd.DataFrame(ROWS, columns=["ticket_id", "event", "event_time"])


def test_a_run_produces_every_part_of_the_analysis():
    analysis = run(make_config(), FRAME)

    assert analysis.usable is True
    assert analysis.log.case_count == 2
    assert analysis.discovery.variants
    assert analysis.performance.case_duration.count == 1
    assert analysis.rework.case_count == 2
    assert analysis.conformance.backend == "skipped"


def test_a_stated_flow_turns_conformance_on():
    config = make_config(normative_flow=[
        "Bike dropped off", "Estimate given", "Repair done", "Customer picked up",
    ])

    analysis = run(config, FRAME)

    assert analysis.conformance.backend in ("rules", "alignment")
    # T-2 has not finished, so it is not judged.
    assert analysis.conformance.case_count == 1
    assert analysis.conformance.open_cases_not_judged == 1


def test_an_unusable_file_stops_before_any_mining(tmp_path):
    path = tmp_path / "snapshot.csv"
    pd.DataFrame([
        {"ticket_id": "T-1", "status": "Repair done", "last_updated": "2026-03-04"},
        {"ticket_id": "T-2", "status": "Estimate given", "last_updated": "2026-03-03"},
        {"ticket_id": "T-3", "status": "Repair done", "last_updated": "2026-03-06"},
    ]).to_csv(path, index=False)
    config = make_config(source={"path": str(path)})

    analysis = run(config)

    assert analysis.usable is False
    assert analysis.log is None
    assert analysis.readiness.verdict == "unusable"
    assert analysis.readiness.guidance


def test_a_readable_file_is_analysed_from_disk(tmp_path):
    path = tmp_path / "repairs.csv"
    FRAME.to_csv(path, index=False)
    config = make_config(source={"path": str(path)})

    analysis = run(config)

    assert analysis.usable is True
    assert analysis.profile.detected_layout == "long"
    assert analysis.log.case_count == 2


def test_the_config_decides_the_case_column_not_the_guess(tmp_path):
    path = tmp_path / "log.csv"
    FRAME.assign(id=range(len(FRAME))).to_csv(path, index=False)

    assert run(make_config(source={"path": str(path)})).usable is True


def test_a_config_cannot_turn_a_snapshot_into_a_process(tmp_path):
    path = tmp_path / "snapshot.csv"
    pd.DataFrame([
        {"ticket_id": f"T-{index}", "status": "Open", "created_at": "2026-02-01",
         "last_updated": "2026-03-04"} for index in range(6)
    ]).to_csv(path, index=False)
    config = make_config(source={"path": str(path)}, shape={
        "layout": "wide", "activity_column": None, "timestamp_column": None,
        "milestone_columns": {"created_at": "Bike dropped off",
                              "last_updated": "Repair done"},
    })

    assert run(config).usable is False


def test_a_compact_date_format_gets_through_the_check(tmp_path):
    path = tmp_path / "log.csv"
    FRAME.assign(event_time=["20260302", "20260303", "20260304", "20260305",
                             "20260303", "20260304"]).to_csv(path, index=False)

    analysis = run(make_config(source={"path": str(path)},
                               timestamps={"format": "%Y%m%d"}))

    assert analysis.usable is True
    assert analysis.log.quality.rows_missing_timestamp == 0


def test_unfinished_cases_stay_out_of_every_timing_unless_included():
    apart = run(make_config(), FRAME)
    mixed = run(make_config(cases={"incomplete": "include"}), FRAME)
    first_step = ("Bike dropped off", "Estimate given")

    assert apart.performance.transition(*first_step).stat.count == 1
    assert apart.performance.case_duration.count == 1
    assert mixed.performance.transition(*first_step).stat.count == 2
    assert mixed.performance.case_duration.count == 2
