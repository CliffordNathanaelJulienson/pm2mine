"""The worked examples ship with the repository, so they have to keep working."""

from pathlib import Path

from pm2mine.analysis import run
from pm2mine.config import load_config
from pm2mine.report import build_report
from tests.synth import generate_invoice_table

EXAMPLE = Path("examples/bike-repair/process_config.yaml")
INVOICES = Path("examples/invoice-approval/process_config.yaml")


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


def test_the_invoice_export_is_the_one_the_generator_writes():
    written = (INVOICES.parent / "invoices_2026.csv").read_text(encoding="utf-8")

    assert written == generate_invoice_table().to_csv(index=False)


def test_the_invoice_example_finds_what_was_planted():
    analysis = run(load_config(INVOICES))
    worst = analysis.performance.bottlenecks()[0]

    assert analysis.log.case_count == 90
    assert worst.pair == ("Invoice checked", "Payment approved")
    # Four working days, at eight hours each.
    assert worst.stat.median == 32.0
    assert analysis.performance.open_cases == 6
    assert analysis.conformance.deviation_counts == {"missing_step": 10}


def test_the_invoice_dates_are_read_day_first():
    log = run(load_config(INVOICES)).log

    assert log.quality.date_note is None
    assert str(log.events["timestamp"].min().date()) == "2026-01-05"
