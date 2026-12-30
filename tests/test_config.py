import copy
from pathlib import Path

import pytest
import yaml

from pm2mine.config import (
    ConfigError,
    build_config,
    load_config,
    validate_config,
)

FIXTURES = Path(__file__).parent / "fixtures" / "config"


def test_full_config_loads_every_section():
    config = load_config(FIXTURES / "full.yaml")

    assert config.process.name == "Bike repair jobs"
    assert config.source.path == "exports/repairs_*.csv"
    assert config.shape.layout == "wide"
    assert config.shape.milestone_columns["repaired_at"] == "Repair done"
    assert config.timestamps.timezone == "America/Toronto"
    assert config.activities.aliases["PICKED UP"] == "Customer picked up"
    assert config.calendar.working_days == ("tue", "wed", "thu", "fri", "sat")
    assert config.calendar.working_hours == ("10:00", "18:00")
    assert config.cases.end_states == ("Customer picked up",)
    assert config.analysis.variant_coverage == 0.80
    assert config.privacy.carry_attributes == ("bike_type", "mechanic")


def test_minimal_config_fills_defaults():
    config = load_config(FIXTURES / "minimal.yaml")

    assert config.process.config_version == 1
    assert config.source.format == "csv"
    assert config.source.encoding == "utf-8"
    assert config.timestamps.granularity == "day"
    assert config.timestamps.semantics == "completion"
    assert config.timestamps.tie_break == "source_order"
    assert config.calendar.duration_basis == "business"
    assert config.calendar.working_days == ("mon", "tue", "wed", "thu", "fri")
    assert config.cases.incomplete == "flag"
    assert config.analysis.min_sample_for_claim == 20
    assert config.analysis.conformance_backend == "auto"
    assert config.privacy.hash_case_ids is False
    assert config.normative is None


def test_normative_flow_parses_required_and_optional_steps():
    config = load_config(FIXTURES / "full.yaml")

    steps = config.normative.flow
    assert [step.activities for step in steps] == [
        ("Bike dropped off",),
        ("Estimate given",),
        ("Parts ordered",),
        ("Repair done",),
        ("Customer picked up",),
    ]
    assert [step.optional for step in steps] == [False, False, True, False, False]
    assert config.normative.repeatable == ("Parts ordered",)


def test_normative_flow_parses_a_parallel_block():
    config = build_config(
        {
            "process": {"name": "Bike repair jobs"},
            "source": {"path": "exports/repairs.csv"},
            "shape": {
                "layout": "long",
                "case_column": "ticket_id",
                "activity_column": "event",
                "timestamp_column": "event_time",
            },
            "activities": {
                "canonical": [
                    "Bike dropped off",
                    "Wheel trued",
                    "Brakes adjusted",
                    "Customer picked up",
                ]
            },
            "normative_flow": [
                "Bike dropped off",
                {"parallel": ["Wheel trued", "Brakes adjusted"]},
                "Customer picked up",
            ],
        }
    )

    parallel_step = config.normative.flow[1]
    assert parallel_step.activities == ("Wheel trued", "Brakes adjusted")
    assert parallel_step.is_parallel is True
    assert parallel_step.optional is False
    assert config.normative.flow[0].is_parallel is False


def test_normative_flow_lists_every_activity_it_mentions():
    config = load_config(FIXTURES / "full.yaml")

    assert config.normative.mentioned_activities() == {
        "Bike dropped off",
        "Estimate given",
        "Parts ordered",
        "Repair done",
        "Customer picked up",
    }


# --- validation -------------------------------------------------------------

BASE = {
    "process": {"name": "Bike repair jobs", "config_version": 1},
    "source": {"path": "exports/repairs.csv", "format": "csv"},
    "shape": {
        "layout": "long",
        "case_column": "ticket_id",
        "activity_column": "event",
        "timestamp_column": "event_time",
    },
    "activities": {
        "canonical": [
            "Bike dropped off",
            "Estimate given",
            "Parts ordered",
            "Repair done",
            "Customer picked up",
        ]
    },
    "cases": {"end_states": ["Customer picked up"]},
}


def raw_config(**overrides):
    raw = copy.deepcopy(BASE)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(raw.get(key), dict):
            raw[key] = {**raw[key], **value}
        else:
            raw[key] = value
    return raw


def error_keys(raw):
    return {issue.key for issue in validate_config(raw).errors}


def warning_keys(raw):
    return {issue.key for issue in validate_config(raw).warnings}


def test_a_complete_config_reports_no_errors():
    assert validate_config(raw_config()).ok is True
    assert error_keys(raw_config()) == set()


def test_wide_layout_needs_milestone_columns():
    raw = raw_config(shape={"layout": "wide", "activity_column": None,
                            "timestamp_column": None})
    assert "shape.milestone_columns" in error_keys(raw)


def test_wide_layout_rejects_long_layout_columns():
    raw = raw_config(shape={"layout": "wide",
                            "milestone_columns": {"dropped_at": "Bike dropped off"}})
    assert "shape.activity_column" in error_keys(raw)


def test_long_layout_needs_an_activity_column():
    raw = raw_config(shape={"activity_column": None})
    assert "shape.activity_column" in error_keys(raw)


def test_long_layout_rejects_milestone_columns():
    raw = raw_config(shape={"milestone_columns": {"dropped_at": "Bike dropped off"}})
    assert "shape.milestone_columns" in error_keys(raw)


def test_normative_flow_cannot_name_an_unknown_activity():
    raw = raw_config(normative_flow=["Bike dropped off", "Frame welded"])
    assert "normative_flow" in error_keys(raw)


def test_normative_flow_rejects_an_unknown_entry_form():
    raw = raw_config(normative_flow=["Bike dropped off", {"loop": "Parts ordered"}])
    assert "normative_flow" in error_keys(raw)


def test_repeatable_cannot_name_an_unknown_activity():
    raw = raw_config(repeatable=["Frame welded"])
    assert "repeatable" in error_keys(raw)


def test_end_states_cannot_name_an_unknown_activity():
    raw = raw_config(cases={"end_states": ["Frame welded"]})
    assert "cases.end_states" in error_keys(raw)


def test_normative_order_tie_break_needs_a_normative_flow():
    raw = raw_config(timestamps={"tie_break": "normative_order"})
    assert "timestamps.tie_break" in error_keys(raw)


def test_alias_must_point_at_a_canonical_activity():
    raw = raw_config(activities={"aliases": {"dropped off": "Dropped Off"}})
    assert "activities.aliases" in error_keys(raw)


def test_an_activity_cannot_be_both_kept_and_dropped():
    raw = raw_config(activities={"drop": ["Parts ordered"]})
    assert "activities.drop" in error_keys(raw)


def test_business_durations_need_working_days():
    raw = raw_config(calendar={"duration_basis": "business", "working_days": []})
    assert "calendar.working_days" in error_keys(raw)


def test_working_days_must_be_real_day_names():
    raw = raw_config(calendar={"working_days": ["mon", "funday"]})
    assert "calendar.working_days" in error_keys(raw)


def test_hours_that_end_before_they_start_are_a_night_shift_to_confirm():
    raw = raw_config(calendar={"working_hours": ["22:00", "06:00"]},
                     timestamps={"granularity": "minute"})
    assert "calendar.working_hours" not in error_keys(raw)
    assert "calendar.working_hours" in warning_keys(raw)


def test_a_day_that_opens_and_closes_at_the_same_time_is_rejected():
    raw = raw_config(calendar={"working_hours": ["09:00", "09:00"]},
                     timestamps={"granularity": "minute"})
    assert "calendar.working_hours" in error_keys(raw)


@pytest.mark.parametrize("written, read", [
    ("[09:00, 17:00]", ("09:00", "17:00")),
    ("[9, 17]", ("09:00", "17:00")),
    ("[7:30, 16:00]", ("07:30", "16:00")),
    ("['9:00', '24:00']", ("09:00", "00:00")),
])
def test_working_hours_can_be_typed_without_quotes(written, read):
    raw = raw_config(calendar=yaml.safe_load(f"working_hours: {written}"),
                     timestamps={"granularity": "minute"})

    assert "calendar.working_hours" not in error_keys(raw)
    assert build_config(raw).calendar.working_hours == read


def test_a_date_format_has_to_be_a_known_name_or_a_pattern():
    assert "timestamps.format" in error_keys(
        raw_config(timestamps={"format": "DD/MM/YYYY"}))
    for good in ("auto", "day_first", "month_first", "%d/%m/%Y"):
        assert "timestamps.format" not in error_keys(
            raw_config(timestamps={"format": good}))


def test_hashing_needs_a_private_phrase():
    assert "privacy.hash_key" in error_keys(
        raw_config(privacy={"hash_case_ids": True}))
    assert "privacy.hash_key" not in error_keys(
        raw_config(privacy={"hash_case_ids": True, "hash_key": "a long phrase"}))


def test_a_yaml_typo_is_explained_with_a_line_number(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text("process:\n  name: [oops\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="line"):
        load_config(path)


def test_an_export_beside_the_config_is_found_from_any_folder(tmp_path):
    (tmp_path / "exports").mkdir()
    (tmp_path / "exports" / "jobs_march.csv").write_text("a\n1\n", encoding="utf-8")
    text = (FIXTURES / "minimal.yaml").read_text(encoding="utf-8")
    path = tmp_path / "process_config.yaml"
    path.write_text(text.replace("exports/repairs.csv", "exports/jobs_*.csv"),
                    encoding="utf-8")

    assert load_config(path).source.path == str(tmp_path / "exports" / "jobs_*.csv")


def test_day_granularity_warns_that_working_hours_are_ignored():
    raw = raw_config(calendar={"working_hours": ["10:00", "18:00"]},
                     timestamps={"granularity": "day"})
    assert "calendar.working_hours" in warning_keys(raw)
    assert "calendar.working_hours" not in error_keys(raw)


def test_variant_coverage_must_be_a_proportion():
    assert "analysis.variant_coverage" in error_keys(
        raw_config(analysis={"variant_coverage": 80})
    )


def test_unsupported_config_version_is_rejected():
    assert "process.config_version" in error_keys(
        raw_config(process={"config_version": 2})
    )


def test_timezone_must_be_a_real_zone():
    assert "timestamps.timezone" in error_keys(
        raw_config(timestamps={"timezone": "America/Nowhere"})
    )


def test_case_window_must_run_forwards():
    assert "cases.window" in error_keys(
        raw_config(cases={"window": ["2026-06-30", "2026-01-01"]})
    )


def test_format_must_agree_with_the_file_extension():
    assert "source.format" in error_keys(
        raw_config(source={"path": "exports/repairs.xlsx", "format": "csv"})
    )


def test_a_sheet_name_on_a_csv_is_a_warning():
    assert "source.sheet" in warning_keys(raw_config(source={"sheet": "Sheet1"}))


def test_missing_end_states_warns_that_open_cases_cannot_be_found():
    raw = raw_config(cases={"end_states": []})
    assert "cases.end_states" in warning_keys(raw)
    assert "cases.end_states" not in error_keys(raw)


def test_required_fields_are_reported_together():
    keys = error_keys({"shape": {"layout": "long"}})
    assert {"process.name", "source.path", "shape.case_column",
            "activities.canonical"} <= keys


def test_loading_an_invalid_config_raises_with_every_problem_named():
    bad = FIXTURES / "invalid.yaml"
    with pytest.raises(ConfigError) as caught:
        load_config(bad)
    message = str(caught.value)
    assert "activities.canonical" in message
    assert "normative_flow" in message
