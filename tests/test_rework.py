from pm2mine.rework import find_rework
from tests.helpers import log_from_traces

HAPPY = ["Bike dropped off", "Estimate given", "Repair done", "Customer picked up"]
REDONE = ["Bike dropped off", "Estimate given", "Repair done", "Estimate given",
          "Repair done", "Customer picked up"]

# Ten cases, three of which redo the estimate and the repair. Planted.
TRACES = {f"T-{index}": HAPPY for index in range(1, 8)}
TRACES.update({f"T-{index}": REDONE for index in range(8, 11)})


def test_the_planted_rework_rate_comes_back():
    rework = find_rework(log_from_traces(TRACES))

    assert rework.case_count == 10
    assert rework.cases_with_any_rework == 3
    assert rework.rework_rate == 0.3


def test_rework_is_broken_down_by_activity():
    rework = find_rework(log_from_traces(TRACES))

    repeated = rework.activity("Repair done")
    assert repeated.cases_with_repeat == 3
    assert repeated.repeat_rate == 0.3
    assert repeated.extra_occurrences == 3


def test_an_activity_nobody_repeats_reports_none():
    rework = find_rework(log_from_traces(TRACES))

    assert rework.activity("Customer picked up").cases_with_repeat == 0


def test_a_step_repeated_back_to_back_counts_as_a_self_loop():
    traces = {"T-1": ["Bike dropped off", "Parts ordered", "Parts ordered",
                      "Customer picked up"]}

    rework = find_rework(log_from_traces(traces))

    assert rework.activity("Parts ordered").self_loops == 1


def test_going_back_and_forth_between_two_steps_is_counted():
    rework = find_rework(log_from_traces(TRACES))

    assert rework.ping_pong[("Repair done", "Estimate given")] == 3


def test_a_repeat_the_user_said_was_normal_is_marked_expected():
    traces = {"T-1": ["Bike dropped off", "Parts ordered", "Parts ordered",
                      "Repair done", "Customer picked up"]}

    rework = find_rework(log_from_traces(traces), repeatable=("Parts ordered",))

    assert rework.activity("Parts ordered").expected is True
    assert rework.unexpected() == ()


def test_an_unexpected_repeat_is_surfaced_on_its_own():
    rework = find_rework(log_from_traces(TRACES), repeatable=("Parts ordered",))

    surfaced = [item.activity for item in rework.unexpected()]
    assert "Repair done" in surfaced
    assert "Parts ordered" not in surfaced


def test_activities_are_ranked_by_how_much_rework_they_carry():
    traces = dict(TRACES)
    traces["T-11"] = ["Bike dropped off", "Estimate given", "Estimate given",
                      "Repair done", "Customer picked up"]

    rework = find_rework(log_from_traces(traces))

    assert rework.activities[0].activity == "Estimate given"


def test_an_empty_log_finds_no_rework():
    rework = find_rework(log_from_traces({}))

    assert rework.activities == ()
    assert rework.rework_rate == 0.0
