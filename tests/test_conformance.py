import pytest

from pm2mine.conformance import check
from pm2mine.config import parse_normative_flow
from tests.helpers import log_from_traces, make_config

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


def verdict_for(trace, model=STATED, **kwargs):
    result = check(log_from_traces({"T-1": trace}), model, backend="rules", **kwargs)
    return result.verdicts[0]


def test_a_case_that_follows_the_stated_flow_conforms():
    assert verdict_for(FOLLOWS).conforming is True


def test_skipping_an_optional_step_still_conforms():
    with_parts = ["Bike dropped off", "Estimate given", "Parts ordered",
                  "Repair done", "Customer picked up"]
    assert verdict_for(with_parts).conforming is True


def test_a_missing_mandatory_step_is_named():
    verdict = verdict_for(["Bike dropped off", "Estimate given", "Customer picked up"])

    assert verdict.conforming is False
    missing = [item for item in verdict.deviations if item.kind == "missing_step"]
    assert [item.activity for item in missing] == ["Repair done"]


def test_steps_done_in_the_wrong_order_are_flagged():
    verdict = verdict_for(["Bike dropped off", "Repair done", "Estimate given",
                           "Customer picked up"])

    kinds = {item.kind for item in verdict.deviations}
    assert "out_of_order" in kinds


def test_repeating_a_step_the_user_did_not_allow_is_flagged():
    verdict = verdict_for(["Bike dropped off", "Estimate given", "Repair done",
                           "Repair done", "Customer picked up"])

    repeats = [item for item in verdict.deviations if item.kind == "illegal_repeat"]
    assert [item.activity for item in repeats] == ["Repair done"]


def test_repeating_a_step_the_user_allowed_is_fine():
    verdict = verdict_for(["Bike dropped off", "Estimate given", "Parts ordered",
                           "Parts ordered", "Repair done", "Customer picked up"])

    assert verdict.conforming is True


def test_an_activity_the_model_never_mentions_is_flagged():
    verdict = verdict_for(["Bike dropped off", "Estimate given", "Frame welded",
                           "Repair done", "Customer picked up"])

    surprises = [item for item in verdict.deviations
                 if item.kind == "unexpected_activity"]
    assert [item.activity for item in surprises] == ["Frame welded"]


def test_steps_declared_parallel_may_arrive_in_either_order():
    model = parse_normative_flow([
        "Bike dropped off",
        {"parallel": ["Wheel trued", "Brakes adjusted"]},
        "Customer picked up",
    ])
    forwards = ["Bike dropped off", "Wheel trued", "Brakes adjusted",
                "Customer picked up"]
    backwards = ["Bike dropped off", "Brakes adjusted", "Wheel trued",
                 "Customer picked up"]

    assert verdict_for(forwards, model).conforming is True
    assert verdict_for(backwards, model).conforming is True


def test_both_halves_of_a_parallel_step_are_still_required():
    model = parse_normative_flow([
        "Bike dropped off",
        {"parallel": ["Wheel trued", "Brakes adjusted"]},
        "Customer picked up",
    ])
    verdict = verdict_for(["Bike dropped off", "Wheel trued", "Customer picked up"],
                          model)

    assert verdict.conforming is False


def test_results_are_totalled_across_cases():
    traces = {f"T-{index}": FOLLOWS for index in range(1, 9)}
    traces["T-9"] = ["Bike dropped off", "Estimate given", "Customer picked up"]
    traces["T-10"] = ["Bike dropped off", "Estimate given", "Customer picked up"]

    result = check(log_from_traces(traces), STATED, backend="rules")

    assert result.case_count == 10
    assert result.conforming_cases == 8
    assert result.conforming_share == 0.8
    assert result.deviation_counts["missing_step"] == 2


def test_a_flow_almost_nobody_follows_puts_the_model_in_doubt():
    traces = {f"T-{index}": ["Bike dropped off", "Repair done"] for index in range(10)}

    result = check(log_from_traces(traces), STATED, backend="rules")

    assert result.model_suspect is True
    assert any("stated" in note.lower() or "model" in note.lower()
               for note in result.notes)


def test_the_backend_that_ran_is_always_named():
    result = check(log_from_traces({"T-1": FOLLOWS}), STATED, backend="rules")

    assert result.backend == "rules"


def test_alignment_is_declined_when_there_are_too_many_cases():
    result = check(log_from_traces({"T-1": FOLLOWS}), STATED, backend="auto",
                   max_cases_for_alignment=0)

    assert result.backend == "rules"
    assert any("too many" in note.lower() or "cases" in note.lower()
               for note in result.notes)


def test_no_stated_flow_means_no_conformance_check():
    result = check(log_from_traces({"T-1": FOLLOWS}), None)

    assert result.backend == "skipped"
    assert result.case_count == 0
    assert any("no" in note.lower() for note in result.notes)


def test_an_empty_log_checks_nothing_without_failing():
    result = check(log_from_traces({}), STATED, backend="rules")

    assert result.case_count == 0
    assert result.verdicts == ()


# --- the alignment backend --------------------------------------------------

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
