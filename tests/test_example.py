"""The worked example ships with the repository, so it has to keep working."""

from pathlib import Path

from pm2mine.analysis import run
from pm2mine.config import load_config
from pm2mine.report import build_report

EXAMPLE = Path("examples/bike-repair/process_config.yaml")


def test_the_example_config_is_valid_and_runs():
    analysis = run(load_config(EXAMPLE))

    assert analysis.usable is True
    assert analysis.log.case_count == 140


def test_the_example_finds_the_step_that_was_planted_slow():
    analysis = run(load_config(EXAMPLE))

    worst = analysis.performance.bottlenecks()[0]
    assert worst.pair == ("Estimate given", "Repair done")
    assert worst.stat.median == 24.0


def test_the_example_report_reads_end_to_end():
    report = build_report(run(load_config(EXAMPLE)))

    for heading in ("How the work actually flows", "Where the time goes",
                    "What gets done twice", "Against the flow you described",
                    "Check these before acting"):
        assert f"## {heading}" in report
