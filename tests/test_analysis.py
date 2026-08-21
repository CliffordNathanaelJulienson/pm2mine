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
    assert analysis.conformance.case_count == 2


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
