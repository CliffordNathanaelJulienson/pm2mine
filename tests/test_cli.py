import pandas as pd
import yaml

from pm2mine.cli import main

LONG_ROWS = [
    ("T-1", "Bike dropped off", "2026-03-02 09:00"),
    ("T-1", "Estimate given", "2026-03-02 11:00"),
    ("T-1", "Repair done", "2026-03-03 11:00"),
    ("T-1", "Customer picked up", "2026-03-03 15:00"),
    ("T-2", "Bike dropped off", "2026-03-03 09:00"),
    ("T-2", "Estimate given", "2026-03-03 11:00"),
    ("T-2", "Repair done", "2026-03-04 11:00"),
    ("T-2", "Customer picked up", "2026-03-04 15:00"),
]


def write_export(tmp_path):
    path = tmp_path / "repairs.csv"
    pd.DataFrame(LONG_ROWS, columns=["ticket_id", "event", "event_time"]).to_csv(
        path, index=False
    )
    return path


def write_config(tmp_path, **overrides):
    raw = {
        "process": {"name": "Bike repair jobs"},
        "source": {"path": str(write_export(tmp_path))},
        "shape": {"layout": "long", "case_column": "ticket_id",
                  "activity_column": "event", "timestamp_column": "event_time"},
        "activities": {"canonical": ["Bike dropped off", "Estimate given",
                                     "Repair done", "Customer picked up"]},
        "cases": {"end_states": ["Customer picked up"]},
    }
    raw.update(overrides)
    path = tmp_path / "process_config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return path


def test_profile_describes_the_file_and_succeeds(tmp_path, capsys):
    code = main(["profile", str(write_export(tmp_path))])

    printed = capsys.readouterr().out
    assert code == 0
    assert "long" in printed
    assert "ticket_id" in printed


def test_profile_fails_loudly_on_a_snapshot(tmp_path, capsys):
    path = tmp_path / "snapshot.csv"
    pd.DataFrame([
        {"ticket_id": f"T-{index}", "status": "Repair done",
         "last_updated": "2026-03-04"} for index in range(4)
    ]).to_csv(path, index=False)

    code = main(["profile", str(path)])

    printed = capsys.readouterr().out
    assert code == 1
    assert "unusable" in printed
    assert "What would make it work" in printed


def test_validate_reports_a_clean_config(tmp_path, capsys):
    code = main(["validate", str(write_config(tmp_path))])

    assert code == 0
    assert "valid" in capsys.readouterr().out.lower()


def test_validate_names_the_broken_key(tmp_path, capsys):
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump({"shape": {"layout": "sideways"}}), encoding="utf-8")

    code = main(["validate", str(path)])

    printed = capsys.readouterr().out
    assert code == 1
    assert "shape.layout" in printed


def test_analyse_writes_a_report(tmp_path, capsys):
    destination = tmp_path / "out" / "findings.md"

    code = main(["analyse", str(write_config(tmp_path)), "--out", str(destination)])

    assert code == 0
    assert destination.exists()
    assert "Bike repair jobs" in destination.read_text(encoding="utf-8")
    assert "Wrote" in capsys.readouterr().out


def test_analyse_prints_the_report_when_no_destination_is_given(tmp_path, capsys):
    code = main(["analyse", str(write_config(tmp_path))])

    assert code == 0
    assert "How the work actually flows" in capsys.readouterr().out


def test_analyse_refuses_a_bad_config_before_touching_the_data(tmp_path, capsys):
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump({"process": {"name": "x"}}), encoding="utf-8")

    code = main(["analyse", str(path)])

    assert code == 1
    assert "source.path" in capsys.readouterr().err


def test_a_missing_export_is_reported_plainly(tmp_path, capsys):
    config = write_config(tmp_path)
    (tmp_path / "repairs.csv").unlink()

    code = main(["analyse", str(config)])

    assert code == 1
    assert "No file matches" in capsys.readouterr().err


def test_a_column_the_export_does_not_have_is_explained(tmp_path, capsys):
    config = write_config(tmp_path, shape={
        "layout": "long", "case_column": "ticket_id", "activity_column": "event",
        "timestamp_column": "evnt_time"})

    assert main(["analyse", str(config)]) == 1
    assert "did you mean 'event_time'" in capsys.readouterr().err


def test_a_different_export_can_be_named_on_the_command_line(tmp_path, capsys):
    config = write_config(tmp_path)
    moved = tmp_path / "april.csv"
    (tmp_path / "repairs.csv").rename(moved)

    assert main(["analyse", str(config), "--data", str(moved)]) == 0
    assert "april.csv" in capsys.readouterr().out


def test_a_yaml_typo_does_not_print_a_traceback(tmp_path, capsys):
    path = tmp_path / "bad.yaml"
    path.write_text("a: [1", encoding="utf-8")

    assert main(["validate", str(path)]) == 1
    assert "could not be read" in capsys.readouterr().err


def test_profile_accepts_the_case_column_by_hand(tmp_path, capsys):
    export = str(write_export(tmp_path))

    assert main(["profile", export, "--case-column", "ticket_id"]) == 0
    assert main(["profile", export, "--case-column", "nope"]) == 1
    assert "no column named 'nope'" in capsys.readouterr().err
