import pandas as pd

from pm2mine.analysis import run
from pm2mine.report import build_report
from tests.helpers import make_config

HAPPY = ["Bike dropped off", "Estimate given", "Repair done", "Customer picked up"]


def many_cases(count=30):
    rows = []
    for index in range(count):
        day = 2 + (index % 20)
        for step, activity in enumerate(HAPPY):
            rows.append({
                "ticket_id": f"T-{index}",
                "event": activity,
                "event_time": f"2026-03-{day:02d} {9 + step * 2:02d}:00",
            })
    return pd.DataFrame(rows)


def test_the_report_opens_with_the_process_and_the_scope():
    report = build_report(run(make_config(), many_cases()))

    assert "Bike repair jobs" in report
    assert "30 cases" in report


def test_the_report_names_the_conformance_backend_that_ran():
    config = make_config(normative_flow=HAPPY)

    report = build_report(run(config, many_cases()))

    assert "rules backend" in report or "alignment backend" in report


def test_a_skipped_conformance_check_says_why():
    report = build_report(run(make_config(), many_cases()))

    assert "normative_flow" in report


def test_a_thin_sample_is_refused_a_number():
    report = build_report(run(make_config(), many_cases(count=3)))

    assert "not enough" in report.lower()


def test_the_flow_is_drawn_as_a_diagram():
    report = build_report(run(make_config(), many_cases()))

    assert "```mermaid" in report
    assert "-->" in report


def test_the_variants_are_listed_with_their_share():
    report = build_report(run(make_config(), many_cases()))

    assert "Bike dropped off" in report
    assert "100%" in report


def test_the_checklist_asks_the_reader_to_confirm_things_only_they_know():
    report = build_report(run(make_config(), many_cases()))

    checklist = report.split("## Check these before acting")[1]
    assert checklist.count("- [ ]") >= 5


def test_data_quality_problems_are_reported_not_hidden():
    frame = many_cases()
    frame.loc[len(frame)] = {"ticket_id": "T-99", "event": "Frame welded",
                             "event_time": "2026-03-02 09:00"}
    frame.loc[len(frame)] = {"ticket_id": "T-98", "event": "Repair done",
                             "event_time": None}

    report = build_report(run(make_config(), frame))

    assert "Frame welded" in report
    assert "no readable timestamp" in report


def test_an_unusable_file_gets_a_refusal_and_nothing_else(tmp_path):
    path = tmp_path / "snapshot.csv"
    pd.DataFrame([
        {"ticket_id": f"T-{index}", "status": "Repair done",
         "last_updated": "2026-03-04"}
        for index in range(5)
    ]).to_csv(path, index=False)

    report = build_report(run(make_config(source={"path": str(path)})))

    assert "cannot be mined" in report.lower() or "nothing to mine" in report.lower()
    assert "## Where the time goes" not in report
    assert "start recording" in report.lower() or "keep the history" in report.lower()


def test_a_stated_flow_almost_nobody_follows_is_questioned():
    config = make_config(normative_flow=[
        "Bike dropped off", "Parts ordered", "Estimate given", "Repair done",
        "Customer picked up",
    ])

    report = build_report(run(config, many_cases()))

    assert "may be the problem" in report.lower() or "check the model" in report.lower()
    assert "most common" in report.lower()
