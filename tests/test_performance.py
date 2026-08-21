import math

from pm2mine.performance import measure
from pm2mine.worktime import WorkCalendar
from tests.helpers import log_from_timed_traces, make_config

WALL = WorkCalendar(basis="wall_clock")
OFFICE = WorkCalendar(working_days=("mon", "tue", "wed", "thu", "fri"),
                      working_hours=("09:00", "17:00"))

# Every case: drop off at 09:00, estimate 2 hours later, repair 20 hours after
# that. The slow step is planted between "Estimate given" and "Repair done".
PLANTED = {
    "T-1": [("Bike dropped off", "2026-03-02 09:00"),
            ("Estimate given", "2026-03-02 11:00"),
            ("Repair done", "2026-03-03 07:00"),
            ("Customer picked up", "2026-03-03 08:00")],
    "T-2": [("Bike dropped off", "2026-03-03 09:00"),
            ("Estimate given", "2026-03-03 11:00"),
            ("Repair done", "2026-03-04 07:00"),
            ("Customer picked up", "2026-03-04 08:00")],
    "T-3": [("Bike dropped off", "2026-03-04 09:00"),
            ("Estimate given", "2026-03-04 11:00"),
            ("Repair done", "2026-03-05 07:00"),
            ("Customer picked up", "2026-03-05 08:00")],
}


def test_transition_timings_come_back_as_they_were_planted():
    performance = measure(log_from_timed_traces(PLANTED), WALL, min_sample=1)

    slow = performance.transition("Estimate given", "Repair done")
    assert slow.stat.median == 20.0
    assert slow.stat.count == 3
    quick = performance.transition("Bike dropped off", "Estimate given")
    assert quick.stat.median == 2.0


def test_the_slowest_step_is_the_one_that_was_planted_slow():
    performance = measure(log_from_timed_traces(PLANTED), WALL, min_sample=1)

    worst = performance.bottlenecks()[0]
    assert (worst.source, worst.target) == ("Estimate given", "Repair done")


def test_total_time_ranks_a_common_slow_step_above_a_rare_one():
    traces = dict(PLANTED)
    # One case waits 30 hours on parts. That is the worst single wait, but it
    # happens once, so it holds less total time than a 20 hour step every case
    # goes through.
    traces["T-4"] = [("Bike dropped off", "2026-03-05 09:00"),
                     ("Parts ordered", "2026-03-05 10:00"),
                     ("Repair done", "2026-03-06 16:00"),
                     ("Customer picked up", "2026-03-06 17:00")]

    performance = measure(log_from_timed_traces(traces), WALL, min_sample=1)

    by_total = performance.bottlenecks()[0]
    by_median = performance.bottlenecks_by_median()[0]
    assert (by_total.source, by_total.target) == ("Estimate given", "Repair done")
    assert (by_median.source, by_median.target) == ("Parts ordered", "Repair done")


def test_case_duration_ignores_cases_that_have_not_finished():
    traces = dict(PLANTED)
    traces["T-9"] = [("Bike dropped off", "2026-03-06 09:00"),
                     ("Estimate given", "2026-03-06 10:00")]

    performance = measure(log_from_timed_traces(traces), WALL, min_sample=1)

    assert performance.case_duration.count == 3
    assert performance.case_duration.median == 23.0
    assert performance.open_cases == 1


def test_a_claim_below_the_sample_floor_is_marked_as_thin():
    performance = measure(log_from_timed_traces(PLANTED), WALL, min_sample=20)

    assert performance.case_duration.enough is False
    assert performance.transition("Estimate given", "Repair done").stat.enough is False


def test_business_hours_shorten_a_gap_that_runs_overnight():
    performance = measure(log_from_timed_traces(PLANTED), OFFICE, min_sample=1)

    # 11:00 to 17:00 on the first day, then 09:00 to 07:00 counts nothing before
    # opening: six working hours, not twenty.
    assert performance.transition("Estimate given", "Repair done").stat.median == 6.0


def test_waiting_after_an_activity_is_summarised_per_activity():
    performance = measure(log_from_timed_traces(PLANTED), WALL, min_sample=1)

    assert performance.activity_wait["Estimate given"].median == 20.0
    assert "Customer picked up" not in performance.activity_wait


def test_an_empty_log_measures_nothing_without_failing():
    performance = measure(log_from_timed_traces({}), WALL, min_sample=1)

    assert performance.transitions == ()
    assert math.isnan(performance.case_duration.median)
    assert performance.bottlenecks() == ()
