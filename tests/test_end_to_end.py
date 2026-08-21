"""Plant a known bottleneck, a known rework rate and a known number of
deviations, then check the analysis finds exactly those."""

from pm2mine.analysis import run
from pm2mine.report import build_report
from tests.helpers import make_config
from tests.synth import ESTIMATED, HAPPY_PATH, REPAIRED, generate_repair_log

CONFIG = make_config(
    normative_flow=list(HAPPY_PATH),
    calendar={"working_days": ["mon", "tue", "wed", "thu", "fri"],
              "working_hours": ["09:00", "17:00"]},
    analysis={"min_sample_for_claim": 20, "conformance_backend": "rules"},
)


def analysed(**kwargs):
    frame, truth = generate_repair_log(**kwargs)
    return run(CONFIG, frame), truth


def test_every_planted_case_survives_into_the_log():
    analysis, truth = analysed()

    assert analysis.log.case_count == truth.case_count


def test_the_happy_path_comes_back_as_the_most_common_variant():
    analysis, truth = analysed()

    assert analysis.discovery.variants[0].sequence == truth.happy_path


def test_the_planted_bottleneck_is_the_one_reported():
    analysis, truth = analysed()

    worst = analysis.performance.bottlenecks()[0]
    assert worst.pair == truth.bottleneck
    assert worst.stat.median == truth.bottleneck_hours


def test_the_quick_step_is_measured_as_planted():
    analysis, truth = analysed()

    quick = analysis.performance.transition(*truth.happy_path[:2])
    assert quick.stat.median == truth.quick_step_hours


def test_end_to_end_case_time_matches_what_was_planted():
    analysis, truth = analysed()

    assert analysis.performance.case_duration.median == truth.case_hours
    assert analysis.performance.case_duration.count == truth.finished_cases


def test_the_planted_rework_rate_comes_back():
    analysis, truth = analysed()

    assert analysis.rework.activity(REPAIRED).cases_with_repeat == truth.rework_cases
    assert analysis.rework.cases_with_any_rework == truth.rework_cases


def test_the_planted_deviations_are_the_ones_counted():
    analysis, truth = analysed()

    # Rework cases also carry a deviation naming this activity, as an illegal
    # repeat. Only the skipped-estimate cases are being counted here.
    skipped = sum(
        1
        for verdict in analysis.conformance.verdicts
        if any(item.kind == "missing_step" and item.activity == ESTIMATED
               for item in verdict.deviations)
    )
    assert skipped == truth.deviating_cases
    assert truth.deviating_cases > 0


def test_the_unfinished_cases_are_flagged_and_kept_out_of_the_timings():
    analysis, truth = analysed()

    assert truth.unfinished_cases > 0
    assert len(analysis.log.incomplete_cases()) == truth.unfinished_cases
    assert analysis.performance.open_cases == truth.unfinished_cases


def test_conforming_cases_are_everything_that_was_not_planted_to_deviate():
    analysis, truth = analysed()

    departed = truth.deviating_cases + truth.unfinished_cases + truth.rework_cases
    assert analysis.conformance.conforming_cases == truth.case_count - departed


def test_the_report_survives_a_log_this_size():
    analysis, truth = analysed()

    report = build_report(analysis)

    assert f"{truth.case_count} cases" in report
    assert "Estimate given → Repair done" in report


def test_a_small_log_refuses_to_quote_timings():
    analysis, _ = analysed(cases=6)

    assert analysis.performance.case_duration.enough is False
    assert "not enough" in build_report(analysis).lower()
