"""These need pm4py, and are skipped without it."""

import pytest

from pm2mine.conformance import check
from pm2mine.config import parse_normative_flow
from tests.helpers import log_from_traces

STATED = parse_normative_flow(
    [
        "Bike dropped off",
        "Estimate given",
        {"optional": "Parts ordered"},
        "Repair done",
        "Customer picked up",
    ],
    repeatable=("Parts ordered",),
)

FOLLOWS = ["Bike dropped off", "Estimate given", "Repair done", "Customer picked up"]

pm4py = pytest.importorskip("pm4py", reason="alignment backend needs pm4py")


def align(traces, model=STATED):
    return check(log_from_traces(traces), model, backend="alignment")


def test_auto_reaches_for_alignment_when_pm4py_is_installed():
    result = check(log_from_traces({"T-1": FOLLOWS}), STATED, backend="auto")

    assert result.backend == "alignment"


def test_a_conforming_case_aligns_perfectly():
    result = align({"T-1": FOLLOWS})

    assert result.backend == "alignment"
    assert result.fitness == 1.0
    assert result.verdicts[0].conforming is True


def test_alignment_accepts_a_skipped_optional_step():
    with_parts = ["Bike dropped off", "Estimate given", "Parts ordered",
                  "Repair done", "Customer picked up"]

    assert align({"T-1": FOLLOWS}).fitness == 1.0
    assert align({"T-2": with_parts}).fitness == 1.0


def test_alignment_accepts_a_repeat_the_user_allowed():
    twice = ["Bike dropped off", "Estimate given", "Parts ordered", "Parts ordered",
             "Repair done", "Customer picked up"]

    assert align({"T-1": twice}).fitness == 1.0


def test_alignment_accepts_parallel_steps_in_either_order():
    model = parse_normative_flow([
        "Bike dropped off",
        {"parallel": ["Wheel trued", "Brakes adjusted"]},
        "Customer picked up",
    ])
    forwards = ["Bike dropped off", "Wheel trued", "Brakes adjusted",
                "Customer picked up"]
    backwards = ["Bike dropped off", "Brakes adjusted", "Wheel trued",
                 "Customer picked up"]

    assert align({"T-1": forwards}, model).fitness == 1.0
    assert align({"T-2": backwards}, model).fitness == 1.0


def test_a_missing_step_costs_fitness_and_is_named():
    result = align({"T-1": ["Bike dropped off", "Estimate given",
                            "Customer picked up"]})

    assert result.fitness < 1.0
    assert result.verdicts[0].conforming is False
    missing = [item.activity for item in result.verdicts[0].deviations
               if item.kind == "missing_step"]
    assert "Repair done" in missing


def test_an_activity_the_model_forbids_is_named_as_unexplained():
    result = align({"T-1": ["Bike dropped off", "Estimate given", "Frame welded",
                            "Repair done", "Customer picked up"]})

    kinds = [item.kind for item in result.verdicts[0].deviations]
    assert "unexplained_step" in kinds


def test_both_backends_agree_on_which_cases_conform():
    traces = {
        "T-1": FOLLOWS,
        "T-2": ["Bike dropped off", "Estimate given", "Customer picked up"],
        "T-3": ["Bike dropped off", "Repair done", "Estimate given",
                "Customer picked up"],
    }

    by_rules = check(log_from_traces(traces), STATED, backend="rules")
    by_alignment = check(log_from_traces(traces), STATED, backend="alignment")

    rules_verdicts = {item.case_id: item.conforming for item in by_rules.verdicts}
    alignment_verdicts = {
        item.case_id: item.conforming for item in by_alignment.verdicts
    }
    assert rules_verdicts == alignment_verdicts
