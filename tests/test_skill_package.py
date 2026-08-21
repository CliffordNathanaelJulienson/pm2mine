"""The skill itself is a deliverable, so it gets checked like one."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

SKILL = Path("skills/pm2-process-mining")
SKILL_MD = SKILL / "SKILL.md"
MAX_BODY_LINES = 500
SKILL_CREATOR = Path(
    "/Users/cliffordnj/.claude/plugins/marketplaces/claude-plugins-official"
    "/plugins/skill-creator/skills/skill-creator/scripts"
)


def frontmatter():
    text = SKILL_MD.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    assert match, "SKILL.md has no frontmatter"
    return yaml.safe_load(match.group(1))


def test_the_skill_declares_a_name_and_a_description():
    front = frontmatter()

    assert front["name"] == "pm2-process-mining"
    assert len(front["description"]) <= 1024
    assert "<" not in front["description"] and ">" not in front["description"]


def test_the_description_names_what_would_trigger_it():
    description = frontmatter()["description"].lower()

    for trigger in ("process mining", "csv", "bottleneck", "conformance"):
        assert trigger in description, f"'{trigger}' is missing from the description"


def test_the_body_stays_short_enough_to_read():
    assert len(SKILL_MD.read_text(encoding="utf-8").splitlines()) <= MAX_BODY_LINES


def test_every_reference_the_skill_points_at_exists():
    text = SKILL_MD.read_text(encoding="utf-8")
    referenced = set(re.findall(r"references/([a-z0-9\-]+\.md)", text))

    assert referenced, "SKILL.md points at no reference files"
    for name in sorted(referenced):
        assert (SKILL / "references" / name).exists(), f"missing references/{name}"


def test_no_reference_file_is_left_unmentioned():
    text = SKILL_MD.read_text(encoding="utf-8")
    on_disk = {path.name for path in (SKILL / "references").glob("*.md")}

    for name in sorted(on_disk):
        assert name in text, f"references/{name} exists but nothing points at it"


def test_the_commands_the_skill_gives_are_commands_that_exist():
    from pm2mine.cli import build_parser

    text = SKILL_MD.read_text(encoding="utf-8")
    used = set(re.findall(r"python -m pm2mine ([a-z]+)", text))
    known = set(build_parser()._subparsers._group_actions[0].choices)

    assert used, "SKILL.md documents no commands"
    assert used <= known, f"documented but not implemented: {sorted(used - known)}"


@pytest.mark.skipif(not SKILL_CREATOR.exists(), reason="skill-creator is not installed")
def test_the_skill_passes_skill_creator_validation():
    result = subprocess.run(
        [sys.executable, str(SKILL_CREATOR / "quick_validate.py"), str(SKILL)],
        capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
