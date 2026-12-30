"""Load and validate `process_config.yaml`.

The config is the interface between the intake conversation and every analysis
that follows. It is the only thing that makes one generated skill differ from
another, so it is read and hand-edited by people who do not write code. Errors
raised here are written for them.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, time
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from pm2mine.dates import NAMED_FORMATS
from pm2mine.tables import resolve_paths

WORKDAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DEFAULT_WORKING_DAYS = ("mon", "tue", "wed", "thu", "fri")
DEFAULT_WORKING_HOURS = ("09:00", "17:00")
SUPPORTED_CONFIG_VERSION = 1


# --- reading raw YAML --------------------------------------------------------


def _section(raw: dict, name: str) -> dict:
    value = raw.get(name) or {}
    return value if isinstance(value, dict) else {}


def _tuple(value, default: tuple = ()) -> tuple:
    if value is None:
        return default
    if isinstance(value, (list, tuple)):
        return tuple(value)
    return (value,)


def _clock(value) -> str:
    """A time of day as HH:MM.

    YAML reads an unquoted 17:00 as the number 1020, counting in base 60, and a
    bare 9 as nine. Both are what people type, so both are understood here.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        hours, minutes = (value, 0) if value <= 24 else divmod(value, 60)
        text = f"{hours:02d}:{minutes:02d}"
    else:
        text = str(value).strip()
        if text[1:2] == ":":
            text = "0" + text
    return "00:00" if text in ("24:00", "24:00:00") else text


def _format_from_path(path: str) -> str:
    return "xlsx" if Path(path).suffix.lower() in {".xlsx", ".xlsm", ".xls"} else "csv"


@dataclass(frozen=True)
class Process:
    name: str
    description: str = ""
    config_version: int = SUPPORTED_CONFIG_VERSION


@dataclass(frozen=True)
class Source:
    path: str
    format: str = "csv"
    sheet: str | None = None
    encoding: str = "utf-8"


@dataclass(frozen=True)
class Shape:
    layout: str
    case_column: str
    milestone_columns: dict[str, str] = field(default_factory=dict)
    activity_column: str | None = None
    timestamp_column: str | None = None


@dataclass(frozen=True)
class Timestamps:
    format: str = "auto"
    timezone: str | None = None
    granularity: str = "day"
    semantics: str = "completion"
    tie_break: str = "source_order"


@dataclass(frozen=True)
class Activities:
    canonical: tuple[str, ...] = ()
    aliases: dict[str, str] = field(default_factory=dict)
    drop: tuple[str, ...] = ()


@dataclass(frozen=True)
class Calendar:
    duration_basis: str = "business"
    working_days: tuple[str, ...] = DEFAULT_WORKING_DAYS
    working_hours: tuple[str, str] = DEFAULT_WORKING_HOURS
    holidays: tuple[str, ...] = ()


@dataclass(frozen=True)
class Cases:
    window: tuple[str, str] | None = None
    incomplete: str = "flag"
    incomplete_rule: str = "last_activity_not_in_end_states"
    end_states: tuple[str, ...] = ()


@dataclass(frozen=True)
class Analysis:
    min_sample_for_claim: int = 20
    variant_coverage: float = 0.80
    conformance_backend: str = "auto"
    max_cases_for_alignment: int = 50000


@dataclass(frozen=True)
class Privacy:
    hash_case_ids: bool = False
    hash_key: str = ""
    carry_attributes: tuple[str, ...] = ()


@dataclass(frozen=True)
class FlowStep:
    """One position in the stated flow.

    A step holds more than one activity when the user said those activities
    happen together in no fixed order.
    """

    activities: tuple[str, ...]
    optional: bool = False

    @property
    def is_parallel(self) -> bool:
        return len(self.activities) > 1


@dataclass(frozen=True)
class NormativeModel:
    """The way the user says the work is supposed to go.

    Stated, never discovered. Discovering a model from the log and then checking
    the log against it proves nothing.
    """

    flow: tuple[FlowStep, ...]
    repeatable: tuple[str, ...] = ()

    def mentioned_activities(self) -> set[str]:
        return {name for step in self.flow for name in step.activities}


def parse_normative_flow(entries, repeatable=()) -> NormativeModel | None:
    """Build a `NormativeModel` from the YAML flow list.

    Assumes the entries already passed validation; malformed forms are reported
    there, in language the user can act on, not raised from here.
    """
    if not entries:
        return None

    steps = []
    for entry in entries:
        if isinstance(entry, str):
            steps.append(FlowStep(activities=(entry,)))
        elif isinstance(entry, dict) and "optional" in entry:
            steps.append(FlowStep(activities=(entry["optional"],), optional=True))
        elif isinstance(entry, dict) and "parallel" in entry:
            steps.append(FlowStep(activities=tuple(entry["parallel"])))
        else:
            raise ValueError(f"unparseable normative_flow entry: {entry!r}")

    return NormativeModel(flow=tuple(steps), repeatable=_tuple(repeatable))


@dataclass(frozen=True)
class ProcessConfig:
    process: Process
    source: Source
    shape: Shape
    activities: Activities
    timestamps: Timestamps = Timestamps()
    calendar: Calendar = Calendar()
    cases: Cases = Cases()
    analysis: Analysis = Analysis()
    privacy: Privacy = Privacy()
    normative: NormativeModel | None = None


def build_config(raw: dict) -> ProcessConfig:
    """Turn parsed YAML into a `ProcessConfig`, applying every default."""
    process_raw = _section(raw, "process")
    source_raw = _section(raw, "source")
    shape_raw = _section(raw, "shape")
    timestamps_raw = _section(raw, "timestamps")
    activities_raw = _section(raw, "activities")
    calendar_raw = _section(raw, "calendar")
    cases_raw = _section(raw, "cases")
    analysis_raw = _section(raw, "analysis")
    privacy_raw = _section(raw, "privacy")

    source_path = source_raw.get("path", "")
    window = _tuple(cases_raw.get("window"), ()) or None

    return ProcessConfig(
        process=Process(
            name=process_raw.get("name", ""),
            description=process_raw.get("description", ""),
            config_version=process_raw.get("config_version", SUPPORTED_CONFIG_VERSION),
        ),
        source=Source(
            path=source_path,
            format=source_raw.get("format") or _format_from_path(source_path),
            sheet=source_raw.get("sheet"),
            encoding=source_raw.get("encoding") or "utf-8",
        ),
        shape=Shape(
            layout=shape_raw.get("layout", ""),
            case_column=shape_raw.get("case_column", ""),
            milestone_columns=dict(shape_raw.get("milestone_columns") or {}),
            activity_column=shape_raw.get("activity_column"),
            timestamp_column=shape_raw.get("timestamp_column"),
        ),
        timestamps=Timestamps(
            format=timestamps_raw.get("format") or "auto",
            timezone=timestamps_raw.get("timezone"),
            granularity=timestamps_raw.get("granularity") or "day",
            semantics=timestamps_raw.get("semantics") or "completion",
            tie_break=timestamps_raw.get("tie_break") or "source_order",
        ),
        activities=Activities(
            canonical=_tuple(activities_raw.get("canonical")),
            aliases=dict(activities_raw.get("aliases") or {}),
            drop=_tuple(activities_raw.get("drop")),
        ),
        calendar=Calendar(
            duration_basis=calendar_raw.get("duration_basis") or "business",
            working_days=_tuple(calendar_raw.get("working_days"), DEFAULT_WORKING_DAYS),
            working_hours=tuple(
                _clock(value)
                for value in _tuple(
                    calendar_raw.get("working_hours"), DEFAULT_WORKING_HOURS
                )
            ),
            holidays=_tuple(calendar_raw.get("holidays")),
        ),
        cases=Cases(
            window=window,
            incomplete=cases_raw.get("incomplete") or "flag",
            incomplete_rule=cases_raw.get("incomplete_rule")
            or "last_activity_not_in_end_states",
            end_states=_tuple(cases_raw.get("end_states")),
        ),
        analysis=Analysis(
            min_sample_for_claim=analysis_raw.get("min_sample_for_claim", 20),
            variant_coverage=analysis_raw.get("variant_coverage", 0.80),
            conformance_backend=analysis_raw.get("conformance_backend") or "auto",
            max_cases_for_alignment=analysis_raw.get("max_cases_for_alignment", 50000),
        ),
        privacy=Privacy(
            hash_case_ids=bool(privacy_raw.get("hash_case_ids", False)),
            hash_key=str(privacy_raw.get("hash_key") or ""),
            carry_attributes=_tuple(privacy_raw.get("carry_attributes")),
        ),
        normative=parse_normative_flow(
            raw.get("normative_flow"), raw.get("repeatable")
        ),
    )


# --- validation -------------------------------------------------------------
#
# Two severities. An error means the analysis would be wrong, so nothing runs.
# A warning means the analysis will run but the intake conversation should ask
# about it. Every message names what to change and why it matters.

LAYOUTS = ("long", "wide")
FORMATS = ("csv", "xlsx")
GRANULARITIES = ("day", "minute", "second")
SEMANTICS = ("start", "completion", "recorded")
TIE_BREAKS = ("normative_order", "source_order", "alphabetical")
DURATION_BASES = ("business", "wall_clock")
INCOMPLETE_POLICIES = ("flag", "exclude", "include")
INCOMPLETE_RULES = ("last_activity_not_in_end_states",)
CONFORMANCE_BACKENDS = ("auto", "rules", "alignment")
SPREADSHEET_SUFFIXES = (".xlsx", ".xlsm", ".xls")
TEXT_SUFFIXES = (".csv", ".tsv", ".txt")


@dataclass(frozen=True)
class Issue:
    """One problem, tied to the YAML key that causes it."""

    key: str
    message: str

    def __str__(self) -> str:
        return f"{self.key}: {self.message}"


@dataclass(frozen=True)
class ValidationResult:
    errors: tuple[Issue, ...] = ()
    warnings: tuple[Issue, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.errors


class ConfigError(Exception):
    """Raised when a config cannot be used as written."""

    def __init__(self, issues, source=None):
        self.issues = tuple(issues)
        self.source = source
        where = f" in {source}" if source else ""
        count = len(self.issues)
        noun = "problem" if count == 1 else "problems"
        listing = "\n".join(f"  - {issue}" for issue in self.issues)
        super().__init__(f"Found {count} {noun}{where}:\n{listing}")


class _Collector:
    def __init__(self):
        self.errors: list[Issue] = []
        self.warnings: list[Issue] = []

    def error(self, key: str, message: str) -> None:
        self.errors.append(Issue(key, message))

    def warn(self, key: str, message: str) -> None:
        self.warnings.append(Issue(key, message))


def _one_of(found, allowed) -> str:
    return f"'{found}' is not one of: {', '.join(allowed)}."


def _parse_date(value) -> bool:
    try:
        date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return False
    return True


def _parse_time(value):
    try:
        return time.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _check_process(raw: dict, issues: _Collector) -> None:
    section = _section(raw, "process")
    if not str(section.get("name", "")).strip():
        issues.error(
            "process.name",
            "Every config needs a process name. It labels the report.",
        )
    version = section.get("config_version", SUPPORTED_CONFIG_VERSION)
    if version != SUPPORTED_CONFIG_VERSION:
        issues.error(
            "process.config_version",
            f"This config says version {version}; this skill reads version "
            f"{SUPPORTED_CONFIG_VERSION}.",
        )


def _check_source(raw: dict, issues: _Collector) -> None:
    section = _section(raw, "source")
    path = str(section.get("path", "")).strip()
    if not path:
        issues.error(
            "source.path",
            "Point this at your export file. A glob such as "
            "'exports/repairs_*.csv' lets next month's file work unchanged.",
        )
        return

    declared = section.get("format") or _format_from_path(path)
    if declared not in FORMATS:
        issues.error("source.format", _one_of(declared, FORMATS))
        return

    suffix = Path(path).suffix.lower()
    if declared == "csv" and suffix in SPREADSHEET_SUFFIXES:
        issues.error(
            "source.format",
            f"Format is 'csv' but the file ends in '{suffix}'. Set format to "
            "'xlsx', or export the sheet as CSV.",
        )
    elif declared == "xlsx" and suffix in TEXT_SUFFIXES:
        issues.error(
            "source.format",
            f"Format is 'xlsx' but the file ends in '{suffix}'. Set format to 'csv'.",
        )

    if section.get("sheet") and declared == "csv":
        issues.warn(
            "source.sheet",
            "A sheet name means nothing for a CSV. It will be ignored.",
        )


def _check_shape(raw: dict, issues: _Collector, canonical: set[str]) -> None:
    section = _section(raw, "shape")

    layout = section.get("layout")
    if layout not in LAYOUTS:
        issues.error(
            "shape.layout",
            f"{_one_of(layout, LAYOUTS)} Use 'long' for one row per event, "
            "'wide' for one row per case with a column per milestone date.",
        )
        return

    if not str(section.get("case_column", "") or "").strip():
        issues.error(
            "shape.case_column",
            "Name the column that identifies one case, such as a job number, a "
            "ticket id or an order number.",
        )

    milestones = section.get("milestone_columns") or {}
    activity_column = section.get("activity_column")
    timestamp_column = section.get("timestamp_column")

    if layout == "wide":
        if not milestones:
            issues.error(
                "shape.milestone_columns",
                "A wide export needs a map of date column -> activity name, "
                "such as 'repaired_at: Repair done'.",
            )
        if activity_column:
            issues.error(
                "shape.activity_column",
                "A wide export has no activity column; the activity names come "
                "from milestone_columns. Set this to null.",
            )
        if timestamp_column:
            issues.error(
                "shape.timestamp_column",
                "A wide export has no single timestamp column; the dates come "
                "from milestone_columns. Set this to null.",
            )
        unknown = sorted(set(milestones.values()) - canonical)
        if canonical and unknown:
            issues.error(
                "shape.milestone_columns",
                f"These milestone activities are not in activities.canonical: "
                f"{', '.join(unknown)}.",
            )
        return

    if not str(activity_column or "").strip():
        issues.error(
            "shape.activity_column",
            "A long export needs the column holding the activity or event name.",
        )
    if not str(timestamp_column or "").strip():
        issues.error(
            "shape.timestamp_column",
            "A long export needs the column holding the event timestamp.",
        )
    if milestones:
        issues.error(
            "shape.milestone_columns",
            "milestone_columns only applies to a wide export. Remove it, or set "
            "shape.layout to 'wide'.",
        )


def _check_timestamps(raw: dict, issues: _Collector) -> None:
    section = _section(raw, "timestamps")

    granularity = section.get("granularity") or "day"
    if granularity not in GRANULARITIES:
        issues.error("timestamps.granularity", _one_of(granularity, GRANULARITIES))

    semantics = section.get("semantics") or "completion"
    if semantics not in SEMANTICS:
        issues.error(
            "timestamps.semantics",
            f"{_one_of(semantics, SEMANTICS)} This decides whether a measured "
            "gap is work or waiting.",
        )

    tie_break = section.get("tie_break") or "source_order"
    if tie_break not in TIE_BREAKS:
        issues.error("timestamps.tie_break", _one_of(tie_break, TIE_BREAKS))
    elif tie_break == "normative_order" and not raw.get("normative_flow"):
        issues.error(
            "timestamps.tie_break",
            "Ordering ties by 'normative_order' needs a normative_flow to order "
            "them by. Add one, or use 'source_order'.",
        )

    written = str(section.get("format") or "auto")
    if written not in NAMED_FORMATS and "%" not in written:
        issues.error(
            "timestamps.format",
            f"'{written}' is not a date format this can read. Use "
            f"{', '.join(NAMED_FORMATS)}, or a pattern such as '%d/%m/%Y %H:%M'.",
        )

    timezone = section.get("timezone")
    if timezone:
        try:
            ZoneInfo(str(timezone))
        except Exception:
            issues.error(
                "timestamps.timezone",
                f"'{timezone}' is not a known time zone. Use a name like "
                "'America/Toronto'.",
            )


def _check_activities(raw: dict, issues: _Collector, canonical: set[str]) -> None:
    section = _section(raw, "activities")
    listed = _tuple(section.get("canonical"))

    if not listed:
        issues.error(
            "activities.canonical",
            "List the activities this process is made of. Everything else in "
            "the config refers back to these names.",
        )

    duplicates = sorted({name for name in listed if listed.count(name) > 1})
    if duplicates:
        issues.error(
            "activities.canonical",
            f"Listed more than once: {', '.join(duplicates)}.",
        )

    aliases = section.get("aliases") or {}
    unknown = sorted({target for target in aliases.values() if target not in canonical})
    if canonical and unknown:
        issues.error(
            "activities.aliases",
            f"These aliases point at names that are not in "
            f"activities.canonical: {', '.join(unknown)}.",
        )

    contradictory = sorted(
        name for name in _tuple(section.get("drop"))
        if name in canonical or name in aliases
    )
    if contradictory:
        issues.error(
            "activities.drop",
            f"Dropped but also kept: {', '.join(contradictory)}. Remove it from "
            "one list or the other.",
        )


def _check_calendar(raw: dict, issues: _Collector) -> None:
    section = _section(raw, "calendar")

    basis = section.get("duration_basis") or "business"
    if basis not in DURATION_BASES:
        issues.error("calendar.duration_basis", _one_of(basis, DURATION_BASES))

    days = _tuple(section.get("working_days"), DEFAULT_WORKING_DAYS)
    unknown = sorted({day for day in days if str(day).lower() not in WORKDAY_NAMES})
    if unknown:
        issues.error(
            "calendar.working_days",
            f"Not day names: {', '.join(str(day) for day in unknown)}. Use "
            f"{', '.join(WORKDAY_NAMES)}.",
        )
    elif basis == "business" and not days:
        issues.error(
            "calendar.working_days",
            "Business-day durations need at least one working day.",
        )

    hours = _tuple(section.get("working_hours"), DEFAULT_WORKING_HOURS)
    if len(hours) != 2:
        issues.error(
            "calendar.working_hours",
            "Give exactly two times, a start and an end, like ['09:00', '17:00'].",
        )
    else:
        opens, closes = (_parse_time(_clock(hours[0])), _parse_time(_clock(hours[1])))
        if opens is None or closes is None:
            issues.error(
                "calendar.working_hours",
                f"Could not read '{hours[0]}' to '{hours[1]}' as times. Use 24-hour "
                "HH:MM.",
            )
        elif opens == closes:
            issues.error(
                "calendar.working_hours",
                f"The day opens and closes at {_clock(hours[0])}. If work runs "
                "around the clock, set calendar.duration_basis to wall_clock.",
            )
        elif opens > closes:
            issues.warn(
                "calendar.working_hours",
                f"{_clock(hours[0])} to {_clock(hours[1])} is read as a night shift "
                "that ends the next morning. If that is not what you meant, swap "
                "the two times.",
            )
        elif (_section(raw, "timestamps").get("granularity") or "day") == "day" and (
            "working_hours" in section
        ):
            issues.warn(
                "calendar.working_hours",
                "Timestamps are dated to the day, so working hours cannot narrow "
                "anything and will be ignored.",
            )

    bad_holidays = [day for day in _tuple(section.get("holidays")) if not _parse_date(day)]
    if bad_holidays:
        issues.error(
            "calendar.holidays",
            f"Not YYYY-MM-DD dates: {', '.join(str(day) for day in bad_holidays)}.",
        )


def _check_normative(raw: dict, issues: _Collector, canonical: set[str]) -> None:
    entries = raw.get("normative_flow")
    named: set[str] = set()

    if entries:
        if not isinstance(entries, list):
            issues.error(
                "normative_flow",
                "Write the flow as a list of steps, one per line.",
            )
            entries = []
        for position, entry in enumerate(entries, start=1):
            if isinstance(entry, str):
                named.add(entry)
            elif isinstance(entry, dict) and "optional" in entry:
                if isinstance(entry["optional"], str):
                    named.add(entry["optional"])
                else:
                    issues.error(
                        "normative_flow",
                        f"Step {position}: 'optional' takes one activity name.",
                    )
            elif isinstance(entry, dict) and "parallel" in entry:
                block = entry["parallel"]
                if isinstance(block, list) and len(block) > 1:
                    named.update(block)
                else:
                    issues.error(
                        "normative_flow",
                        f"Step {position}: 'parallel' takes two or more activity "
                        "names that happen in no fixed order.",
                    )
            else:
                issues.error(
                    "normative_flow",
                    f"Step {position} is not a step. Write an activity name, or "
                    "'optional: Name', or 'parallel: [Name, Name]'.",
                )

        unknown = sorted(named - canonical)
        if unknown:
            issues.error(
                "normative_flow",
                f"These steps are not in activities.canonical: "
                f"{', '.join(unknown)}.",
            )

    repeatable = _tuple(raw.get("repeatable"))
    unknown_repeats = sorted(set(repeatable) - canonical)
    if unknown_repeats:
        issues.error(
            "repeatable",
            f"Not in activities.canonical: {', '.join(unknown_repeats)}.",
        )


def _check_cases(raw: dict, issues: _Collector, canonical: set[str]) -> None:
    section = _section(raw, "cases")

    incomplete = section.get("incomplete") or "flag"
    if incomplete not in INCOMPLETE_POLICIES:
        issues.error("cases.incomplete", _one_of(incomplete, INCOMPLETE_POLICIES))

    rule = section.get("incomplete_rule") or INCOMPLETE_RULES[0]
    if rule not in INCOMPLETE_RULES:
        issues.error("cases.incomplete_rule", _one_of(rule, INCOMPLETE_RULES))

    end_states = _tuple(section.get("end_states"))
    unknown = sorted(set(end_states) - canonical)
    if canonical and unknown:
        issues.error(
            "cases.end_states",
            f"Not in activities.canonical: {', '.join(unknown)}.",
        )
    elif not end_states:
        issues.warn(
            "cases.end_states",
            "Without end states, no case can be called finished, so cases still "
            "in flight will be mixed into the timings and drag them down.",
        )

    window = section.get("window")
    if window:
        dates = _tuple(window)
        if len(dates) != 2 or not all(_parse_date(day) for day in dates):
            issues.error(
                "cases.window",
                "Give exactly two YYYY-MM-DD dates, a start and an end.",
            )
        elif date.fromisoformat(str(dates[0])) > date.fromisoformat(str(dates[1])):
            issues.error(
                "cases.window",
                f"The window starts at {dates[0]} and ends at {dates[1]}, which "
                "is backwards.",
            )


def _check_analysis(raw: dict, issues: _Collector) -> None:
    section = _section(raw, "analysis")

    sample = section.get("min_sample_for_claim", 20)
    if not isinstance(sample, int) or isinstance(sample, bool) or sample < 1:
        issues.error(
            "analysis.min_sample_for_claim",
            "Give a whole number of cases. Below it, the report says "
            "'not enough data' instead of quoting a median.",
        )

    coverage = section.get("variant_coverage", 0.80)
    if not isinstance(coverage, (int, float)) or isinstance(coverage, bool) or not (
        0 < coverage <= 1
    ):
        issues.error(
            "analysis.variant_coverage",
            f"'{coverage}' is not a proportion between 0 and 1. For 80 percent, "
            "write 0.80.",
        )

    backend = section.get("conformance_backend") or "auto"
    if backend not in CONFORMANCE_BACKENDS:
        issues.error(
            "analysis.conformance_backend", _one_of(backend, CONFORMANCE_BACKENDS)
        )

    ceiling = section.get("max_cases_for_alignment", 50000)
    if not isinstance(ceiling, int) or isinstance(ceiling, bool) or ceiling < 1:
        issues.error(
            "analysis.max_cases_for_alignment",
            "Give a whole number of cases above which alignment is too slow to run.",
        )


def _check_privacy(raw: dict, issues: _Collector) -> None:
    section = _section(raw, "privacy")
    if section.get("hash_case_ids") and len(str(section.get("hash_key") or "")) < 8:
        issues.error(
            "privacy.hash_key",
            "Hashing needs a private phrase of at least 8 characters. Without one, "
            "anybody can hash T-0001, T-0002 and so on until they find a match. "
            "Keep the same phrase each month and don't share it.",
        )


def validate_config(raw) -> ValidationResult:
    """Check a parsed config and report every problem at once.

    Returns errors and warnings rather than raising, so the intake conversation
    can show the whole list instead of one problem per round trip.
    """
    issues = _Collector()
    if not isinstance(raw, dict):
        issues.error("", "The config file is empty or is not a set of settings.")
        return ValidationResult(tuple(issues.errors), tuple(issues.warnings))

    canonical = set(_tuple(_section(raw, "activities").get("canonical")))

    _check_process(raw, issues)
    _check_source(raw, issues)
    _check_shape(raw, issues, canonical)
    _check_timestamps(raw, issues)
    _check_activities(raw, issues, canonical)
    _check_calendar(raw, issues)
    _check_normative(raw, issues, canonical)
    _check_cases(raw, issues, canonical)
    _check_analysis(raw, issues)
    _check_privacy(raw, issues)

    return ValidationResult(tuple(issues.errors), tuple(issues.warnings))


# --- the front door ----------------------------------------------------------


def read_raw(path: str | Path):
    """Read the YAML, turning a syntax error into something readable."""
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as problem:
        mark = getattr(problem, "problem_mark", None)
        where = f" near line {mark.line + 1}" if mark else ""
        raise ConfigError(
            [Issue("yaml", f"The file could not be read{where}. Check the "
                           "indentation, and that every quote and bracket is closed.")],
            source=path,
        ) from None


def _locate_source(config: ProcessConfig, config_path: str | Path) -> ProcessConfig:
    """Look for the export beside the config when it isn't in this folder.

    A path is tried as written first. A generated skill is run from anywhere, so
    the folder its config sits in is the next place to look.
    """
    written = Path(config.source.path)
    if written.is_absolute():
        return config
    try:
        resolve_paths(written)
        return config
    except FileNotFoundError:
        beside = Path(config_path).resolve().parent / written
    try:
        resolve_paths(beside)
    except FileNotFoundError:
        return config
    return replace(config, source=replace(config.source, path=str(beside)))


def use_export(config: ProcessConfig, path: str | Path) -> ProcessConfig:
    """The same config, pointed at a different export."""
    return replace(
        config,
        source=replace(
            config.source, path=str(path), format=_format_from_path(str(path))
        ),
    )


def load_config(path: str | Path) -> ProcessConfig:
    """Read a config file, validate it, and build it.

    Raises `ConfigError` naming every problem at once. Warnings are not raised;
    read them with `validate_config` when you need them.
    """
    raw = read_raw(path)
    result = validate_config(raw)
    if not result.ok:
        raise ConfigError(result.errors, source=path)
    return _locate_source(build_config(raw), path)
