"""Write a skill tailored to one user's process.

The generated skill carries its own copy of the analysis code, so its numbers are
calculated the same way every month. The cost is that a copy never receives a
fix made here later. Generate it again to get one.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from pm2mine.config import read_raw

VENDORED_MODULES = (
    "__init__.py",
    "analysis.py",
    "conformance.py",
    "config.py",
    "dates.py",
    "discovery.py",
    "eventlog.py",
    "performance.py",
    "profile.py",
    "report.py",
    "rework.py",
    "tables.py",
    "worktime.py",
)
PACKAGE_ROOT = Path(__file__).resolve().parent
TEMPLATE_ROOT = PACKAGE_ROOT / "generated-skill"
NAME_SUFFIX = "-process-mining"
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024

DAY_LABELS = {
    "mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday",
    "fri": "Friday", "sat": "Saturday", "sun": "Sunday",
}


def slugify(name: str) -> str:
    """A skill name: lowercase, hyphens, nothing else, never over 64 characters."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned) or "process"
    room = MAX_NAME_LENGTH - len(NAME_SUFFIX)
    return (cleaned[:room].strip("-") or "process") + NAME_SUFFIX


def _plain(text: str) -> str:
    """Frontmatter descriptions may not contain angle brackets."""
    return str(text).replace("<", "").replace(">", "").strip()


def _describe_flow(config) -> str:
    if config.normative is None:
        return (
            "_No order was stated, so conformance is skipped. To turn it on, write "
            "the steps in order under `normative_flow` in the config._"
        )
    lines = []
    for step in config.normative.flow:
        if step.is_parallel:
            text = " and ".join(step.activities) + " (in either order)"
        else:
            text = step.activities[0]
        if step.optional:
            text += " (optional)"
        lines.append(f"1. {text}")
    if config.normative.repeatable:
        lines.append("")
        lines.append(
            "Steps that may happen more than once without it counting as rework: "
            + ", ".join(config.normative.repeatable)
            + "."
        )
    return "\n".join(lines)


def _activity_bullets(config) -> str:
    return "\n".join(f"- {name}" for name in config.activities.canonical)


def _next_morning(calendar) -> str:
    opens, closes = calendar.working_hours
    return " the next morning" if closes < opens else ""


def _calendar_phrase(config) -> str:
    calendar = config.calendar
    if calendar.duration_basis == "wall_clock":
        return "Nights and weekends count as elapsed time."
    days = ", ".join(DAY_LABELS.get(day, day) for day in calendar.working_days)
    return (
        f"Work happens {days}, {calendar.working_hours[0]} to "
        f"{calendar.working_hours[1]}{_next_morning(calendar)}. Time outside that is "
        "not counted as delay."
    )


def _calendar_detail(config) -> str:
    calendar = config.calendar
    if calendar.duration_basis == "wall_clock":
        return (
            "Durations are wall clock: every hour between two steps counts, "
            "including nights, weekends and holidays."
        )
    days = ", ".join(DAY_LABELS.get(day, day) for day in calendar.working_days)
    detail = (
        f"Durations are counted in business time. Working days are {days}, "
        f"{calendar.working_hours[0]} to {calendar.working_hours[1]}"
        f"{_next_morning(calendar)}."
    )
    if calendar.holidays:
        detail += f" Holidays excluded: {', '.join(map(str, calendar.holidays))}."
    if config.timestamps.granularity == "day":
        detail += (
            " Timestamps are dated to the day, so durations come out in whole "
            "working days and the hours above are not used."
        )
    return detail


def _incomplete_phrase(config) -> str:
    return {
        "flag": "counted separately and kept out of the timings and the flow check",
        "exclude": "left out of the analysis entirely",
        "include": "mixed in with the finished ones",
    }[config.cases.incomplete]


def _layout_phrase(config) -> str:
    if config.shape.layout == "wide":
        return (
            "one row per case, with a dated column per milestone, unpivoted into "
            "events on the way in"
        )
    return "one row per event, used as it is"


def _description(config, source_path: str) -> str:
    name = _plain(config.process.name)
    text = (
        f"Runs a repeatable process mining analysis of {name} from an export named "
        f"{_plain(Path(source_path).name)}. Use when there is a new {name} export to "
        "analyse, or when someone asks how long the work is taking, where it is "
        "getting stuck, what is being redone, or whether it follows the agreed "
        "steps. Produces a markdown findings report using settings fixed at "
        "intake, so numbers stay comparable from one month to the next."
    )
    return text[:MAX_DESCRIPTION_LENGTH]


def _substitutions(config, config_path) -> dict[str, str]:
    # The path as it was typed. By now `config.source.path` may hold the full
    # path on this computer, which means nothing inside a copied skill.
    source_path = read_raw(config_path)["source"]["path"]
    return {
        "slug": slugify(config.process.name),
        "description": _description(config, source_path),
        "process_name": config.process.name,
        "process_description": (
            config.process.description
            or "No description was given when this skill was made."
        ),
        "generated_on": datetime.now().strftime("%Y-%m-%d"),
        "activity_bullets": _activity_bullets(config),
        "stated_flow": _describe_flow(config),
        "end_states": ", ".join(config.cases.end_states) or "no end state was named",
        "semantics": config.timestamps.semantics,
        "granularity": config.timestamps.granularity,
        "tie_break": config.timestamps.tie_break.replace("_", " "),
        "timezone_phrase": (
            f", in {config.timestamps.timezone}" if config.timestamps.timezone else ""
        ),
        "duration_basis_phrase": (
            "business hours" if config.calendar.duration_basis == "business"
            else "wall clock time"
        ),
        "calendar_phrase": _calendar_phrase(config),
        "calendar_detail": _calendar_detail(config),
        "incomplete": config.cases.incomplete,
        "incomplete_phrase": _incomplete_phrase(config),
        "min_sample": str(config.analysis.min_sample_for_claim),
        "variant_coverage": f"{config.analysis.variant_coverage:.0%}",
        "conformance_backend": config.analysis.conformance_backend,
        "source_path": source_path,
        "source_format": config.source.format,
        "layout": config.shape.layout,
        "layout_phrase": _layout_phrase(config),
        "case_column": config.shape.case_column,
        "date_format": config.timestamps.format.replace("_", " "),
    }


def _render(template: str, values: dict[str, str]) -> str:
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace("{{" + key + "}}", str(value))
    return rendered


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _vendor_modules(destination: Path) -> None:
    package = destination / "scripts" / "pm2mine"
    package.mkdir(parents=True, exist_ok=True)
    for name in VENDORED_MODULES:
        shutil.copyfile(PACKAGE_ROOT / name, package / name)


def generate_skill(config, destination, config_path) -> Path:
    """Write a self-contained skill for this config, and return its folder."""
    if not TEMPLATE_ROOT.exists():
        raise FileNotFoundError(
            f"Cannot find the skill templates at {TEMPLATE_ROOT}. Copy the "
            "whole skill folder again to get them back."
        )

    values = _substitutions(config, config_path)
    folder = Path(destination) / values["slug"]
    folder.mkdir(parents=True, exist_ok=True)

    _write(
        folder / "SKILL.md",
        _render((TEMPLATE_ROOT / "SKILL.md.template").read_text(encoding="utf-8"),
                values),
    )
    _write(
        folder / "references" / "your-process.md",
        _render(
            (TEMPLATE_ROOT / "references" / "your-process.md.template").read_text(
                encoding="utf-8"
            ),
            values,
        ),
    )
    _write(
        folder / "scripts" / "run_analysis.py",
        _render(
            (TEMPLATE_ROOT / "scripts" / "run_analysis.py.template").read_text(
                encoding="utf-8"
            ),
            values,
        ),
    )

    _vendor_modules(folder)
    # Copy the file the user wrote, comments and all.
    shutil.copyfile(config_path, folder / "process_config.yaml")
    return folder
