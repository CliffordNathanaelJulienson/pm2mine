import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

from pm2mine.config import load_config
from pm2mine.generate import generate_skill, slugify

SKILL_CREATOR = (
    Path.home() / ".claude/plugins/marketplaces/claude-plugins-official"
    / "plugins/skill-creator/skills/skill-creator/scripts"
)
ROWS = [
    ("T-1", "Bike dropped off", "2026-03-02 09:00"),
    ("T-1", "Estimate given", "2026-03-02 11:00"),
    ("T-1", "Repair done", "2026-03-03 11:00"),
    ("T-1", "Customer picked up", "2026-03-03 15:00"),
    ("T-2", "Bike dropped off", "2026-03-03 09:00"),
    ("T-2", "Estimate given", "2026-03-03 11:00"),
    ("T-2", "Repair done", "2026-03-04 11:00"),
    ("T-2", "Customer picked up", "2026-03-04 15:00"),
]


@pytest.fixture
def written_config(tmp_path):
    export = tmp_path / "repairs.csv"
    pd.DataFrame(ROWS, columns=["ticket_id", "event", "event_time"]).to_csv(
        export, index=False
    )
    raw = {
        "process": {"name": "Bike repair jobs",
                    "description": "Drop-off through customer pickup"},
        "source": {"path": str(export)},
        "shape": {"layout": "long", "case_column": "ticket_id",
                  "activity_column": "event", "timestamp_column": "event_time"},
        "activities": {"canonical": ["Bike dropped off", "Estimate given",
                                     "Parts ordered", "Repair done",
                                     "Customer picked up"]},
        "normative_flow": ["Bike dropped off", "Estimate given",
                           {"optional": "Parts ordered"}, "Repair done",
                           "Customer picked up"],
        "repeatable": ["Parts ordered"],
        "cases": {"end_states": ["Customer picked up"]},
        "calendar": {"working_days": ["tue", "wed", "thu", "fri", "sat"],
                     "working_hours": ["10:00", "18:00"]},
        "timestamps": {"granularity": "minute", "tie_break": "normative_order"},
    }
    path = tmp_path / "process_config.yaml"
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def test_a_name_becomes_a_valid_skill_slug():
    assert slugify("Bike repair jobs") == "bike-repair-jobs-process-mining"
    assert slugify("Quotes & Invoices (2026!)") == "quotes-invoices-2026-process-mining"
    assert slugify("") == "process-process-mining"


def test_a_very_long_name_is_cut_to_the_limit():
    slug = slugify("a process with an extremely long name " * 4)

    assert len(slug) <= 64
    assert not slug.startswith("-")
    assert "--" not in slug


def test_the_generated_package_has_every_part_it_needs(tmp_path, written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)

    assert (folder / "SKILL.md").exists()
    assert (folder / "process_config.yaml").exists()
    assert (folder / "references" / "your-process.md").exists()
    assert (folder / "scripts" / "run_analysis.py").exists()
    assert (folder / "scripts" / "pm2mine" / "analysis.py").exists()
    assert (folder / "scripts" / "pm2mine" / "conformance.py").exists()


def test_the_generated_skill_describes_this_process_not_a_generic_one(
    tmp_path, written_config
):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)
    body = (folder / "SKILL.md").read_text(encoding="utf-8")

    assert "Bike repair jobs" in body
    assert "Parts ordered" in body
    assert "completion" in body


def test_the_reference_page_explains_the_judgement_calls(tmp_path, written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)
    body = (folder / "references" / "your-process.md").read_text(encoding="utf-8")

    assert "Tuesday" in body
    assert "10:00 to 18:00" in body
    assert "normative order" in body


def test_the_config_is_copied_across_verbatim(tmp_path, written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)

    assert (folder / "process_config.yaml").read_text(encoding="utf-8") == (
        written_config.read_text(encoding="utf-8")
    )


def test_the_vendored_modules_are_copies_not_links(tmp_path, written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)
    vendored = folder / "scripts" / "pm2mine" / "worktime.py"

    assert not vendored.is_symlink()
    assert vendored.read_text(encoding="utf-8") == (
        Path("skills/pm2-process-mining/scripts/pm2mine/worktime.py").read_text(encoding="utf-8")
    )


@pytest.mark.skipif(not SKILL_CREATOR.exists(), reason="skill-creator is not installed")
def test_the_generated_package_passes_skill_creator_validation(tmp_path,
                                                              written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)

    result = subprocess.run(
        [sys.executable, str(SKILL_CREATOR / "quick_validate.py"), str(folder)],
        capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(not SKILL_CREATOR.exists(), reason="skill-creator is not installed")
def test_the_generated_package_can_be_packaged(tmp_path, written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)

    result = subprocess.run(
        [sys.executable, str(SKILL_CREATOR / "package_skill.py"), str(folder),
         str(tmp_path / "dist")],
        capture_output=True, text=True,
        # package_skill.py imports its sibling as `scripts.quick_validate`, which
        # resolves only with its own skill root on the path.
        env={**os.environ, "PYTHONPATH": str(SKILL_CREATOR.parent)},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert list((tmp_path / "dist").glob("*.skill"))


def test_the_generated_skill_runs_and_writes_a_report(tmp_path, written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)
    report = tmp_path / "findings.md"

    result = subprocess.run(
        [sys.executable, str(folder / "scripts" / "run_analysis.py"),
         "--out", str(report)],
        capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    written = report.read_text(encoding="utf-8")
    assert "Bike repair jobs" in written
    assert "How the work actually flows" in written


def test_the_generated_skill_refuses_a_snapshot_the_same_way(tmp_path,
                                                             written_config):
    folder = generate_skill(load_config(written_config), tmp_path / "out",
                            config_path=written_config)
    snapshot = tmp_path / "repairs.csv"
    pd.DataFrame([
        {"ticket_id": f"T-{index}", "status": "Repair done",
         "last_updated": "2026-03-04"} for index in range(6)
    ]).to_csv(snapshot, index=False)

    result = subprocess.run(
        [sys.executable, str(folder / "scripts" / "run_analysis.py")],
        capture_output=True, text=True,
    )

    assert result.returncode == 1
    assert "cannot be mined" in result.stdout.lower()


def test_a_generated_skill_finds_next_months_export_beside_its_config(tmp_path):
    source = Path("examples/invoice-approval")
    config = source / "process_config.yaml"
    folder = generate_skill(load_config(config), tmp_path / "out", config_path=config)
    (folder / "invoices_2027.csv").write_text(
        (source / "invoices_2026.csv").read_text(encoding="utf-8"), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(folder / "scripts" / "run_analysis.py")],
        capture_output=True, text=True, cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert str(Path.cwd()) not in (folder / "SKILL.md").read_text(encoding="utf-8")
    assert "{{" not in (folder / "SKILL.md").read_text(encoding="utf-8")
    assert "{{" not in (folder / "references" / "your-process.md").read_text(
        encoding="utf-8")
