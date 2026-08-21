"""Write the findings up as markdown.

The report states counts and says where they came from. It does not decide what
they mean: a long wait might be a queue, or might be the day somebody gets round
to typing things in, and only the person who runs the shop can tell those apart.
That is what the checklist near the end is for.
"""

from __future__ import annotations

import math
from datetime import datetime

MAX_EDGES_DRAWN = 20
MAX_VARIANTS_LISTED = 8


def _percent(value: float) -> str:
    return f"{value:.0%}"


def _hours(value: float, calendar) -> str:
    """Hours, or working days once a gap is longer than a working day."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not measured"
    per_day = calendar.hours_per_day if calendar else 8.0
    if per_day and value >= per_day:
        return f"{value / per_day:.1f} working days"
    return f"{value:.1f} hours"


def _thin(stat, floor: int) -> str:
    return (
        f"Not enough cases to quote a number here — {stat.count} measured, and this "
        f"report stays quiet below {floor}."
    )


def _node_ids(activities) -> dict[str, str]:
    return {name: f"n{index}" for index, name in enumerate(sorted(activities))}


def _mermaid(discovery) -> list[str]:
    edges = discovery.edges_by_case_frequency()
    if not edges:
        return ["_Only one step was recorded, so there is no flow to draw._", ""]

    drawn = edges[:MAX_EDGES_DRAWN]
    names = {name for pair, _ in drawn for name in pair}
    ids = _node_ids(names)

    lines = ["```mermaid", "graph LR"]
    for name in sorted(names):
        lines.append(f'    {ids[name]}["{name}"]')
    for (source, target), count in drawn:
        share = count / discovery.case_count if discovery.case_count else 0
        lines.append(
            f"    {ids[source]} -->|{count} cases, {_percent(share)}| {ids[target]}"
        )
    lines.append("```")
    if len(edges) > MAX_EDGES_DRAWN:
        lines.append("")
        lines.append(
            f"_Showing the {MAX_EDGES_DRAWN} most travelled steps of "
            f"{len(edges)}. The rest are rarer paths._"
        )
    lines.append("")
    return lines


def _scope(analysis) -> list[str]:
    config, log = analysis.config, analysis.log
    calendar = analysis.calendar
    when = (analysis.generated_at or datetime.now()).strftime("%Y-%m-%d")

    lines = [
        f"# {config.process.name} — what the data shows",
        "",
        f"Run on {when} from `{config.source.path}`.",
    ]
    if config.process.description:
        lines.append(f"Process as described: {config.process.description}.")

    if log.event_count:
        first = log.events["timestamp"].min()
        last = log.events["timestamp"].max()
        lines.append(
            f"Covers **{log.case_count} cases** and {log.event_count} recorded "
            f"steps, from {first:%Y-%m-%d} to {last:%Y-%m-%d}."
        )
    else:
        lines.append("No events survived the config. See the data section below.")

    basis = (
        "business hours ("
        + ", ".join(day.capitalize() for day in calendar.working_days)
        + f", {calendar.working_hours[0]}–{calendar.working_hours[1]})"
        if calendar.basis == "business"
        else "wall clock, including nights and weekends"
    )
    lines += [
        f"Durations are measured in {basis}.",
        "",
        "These are counts taken from your export, not conclusions. The checklist "
        "near the end lists the things only you can confirm.",
        "",
    ]
    return lines


def _data_section(analysis) -> list[str]:
    quality = analysis.log.quality
    lines = [
        "## What the data was",
        "",
        f"- {quality.rows_read} rows read, {quality.events_kept} kept as events.",
    ]
    if quality.milestones_not_reached:
        lines.append(
            f"- {quality.milestones_not_reached} milestone dates were blank. Those "
            "steps had not happened yet, which is normal in a mid-flight export."
        )
    if quality.rows_dropped_by_config:
        lines.append(
            f"- {quality.rows_dropped_by_config} rows were dropped on purpose, by "
            "the drop list in the config."
        )
    if quality.incomplete_cases:
        policy = analysis.config.cases.incomplete
        handled = {
            "flag": "counted separately and kept out of the timing figures",
            "exclude": "left out of this report entirely",
            "include": "mixed in with the finished ones, as the config asks",
        }[policy]
        lines.append(
            f"- {quality.incomplete_cases} cases had not reached an end state. They "
            f"are {handled}."
        )

    for concern in quality.concerns():
        lines.append(f"- {concern}")

    if analysis.readiness.notes:
        lines.append("")
        for note in analysis.readiness.notes:
            lines.append(f"- {note}")

    lines.append("")
    return lines


def _flow_section(analysis) -> list[str]:
    discovery = analysis.discovery
    coverage = analysis.config.analysis.variant_coverage
    lines = ["## How the work actually flows", ""]

    if not discovery.variants:
        return lines + ["No cases to describe.", ""]

    common = discovery.covering(coverage)
    lines.append(
        f"{len(discovery.variants)} different paths were taken. "
        f"{len(common)} of them cover {_percent(coverage)} of cases."
    )
    lines.append("")
    lines.append("| Cases | Share | Path |")
    lines.append("| ---: | ---: | --- |")
    for variant in discovery.variants[:MAX_VARIANTS_LISTED]:
        path = " → ".join(variant.sequence)
        lines.append(
            f"| {variant.case_count} | {_percent(variant.share)} | {path} |"
        )
    if len(discovery.variants) > MAX_VARIANTS_LISTED:
        remaining = len(discovery.variants) - MAX_VARIANTS_LISTED
        lines.append(
            f"| | | _and {remaining} rarer paths_ |"
        )
    lines.append("")
    lines += _mermaid(discovery)
    return lines


def _time_section(analysis) -> list[str]:
    performance = analysis.performance
    calendar = analysis.calendar
    floor = analysis.config.analysis.min_sample_for_claim
    lines = ["## Where the time goes", ""]

    duration = performance.case_duration
    if not duration.count:
        lines.append("No finished cases, so no end-to-end timing.")
    elif not duration.enough:
        lines.append(f"**End to end.** {_thin(duration, floor)}")
    else:
        lines.append(
            f"**End to end.** Half of finished cases took under "
            f"{_hours(duration.median, calendar)}. One in ten took more than "
            f"{_hours(duration.p90, calendar)}. Measured over "
            f"{duration.count} finished cases."
        )
    if performance.open_cases:
        lines.append("")
        lines.append(
            f"{performance.open_cases} cases were still in flight and are not in "
            "that figure. Including them would pull it toward zero and mean nothing."
        )

    lines.append("")
    ranked = performance.bottlenecks(limit=5)
    if ranked:
        lines.append(
            "**The steps holding the most time.** Ranked by total time across all "
            "cases, which is usually what is worth fixing — a small delay every "
            "case goes through outweighs a rare long one."
        )
        lines.append("")
        lines.append("| Step | Cases | Typical wait | Total |")
        lines.append("| --- | ---: | ---: | ---: |")
        for transition in ranked:
            stat = transition.stat
            typical = (
                _hours(stat.median, calendar) if stat.enough
                else f"thin ({stat.count})"
            )
            lines.append(
                f"| {transition.source} → {transition.target} | {stat.count} | "
                f"{typical} | {_hours(stat.total, calendar)} |"
            )
        lines.append("")

        # Only worth saying when a different step is slow per occurrence, and
        # clearly slow. Naming a winner among near-equal medians reads as a
        # finding and is not one.
        slowest = performance.bottlenecks_by_median(limit=1)
        if slowest and slowest[0].stat.enough and slowest[0].pair != ranked[0].pair:
            worst = slowest[0]
            if worst.stat.median >= ranked[0].stat.median * 1.5:
                lines.append(
                    f"A different step is the slowest each time it happens: "
                    f"**{worst.source} → {worst.target}**, at "
                    f"{_hours(worst.stat.median, calendar)}. It holds less total "
                    "time because it happens to fewer cases."
                )
                lines.append("")
    return lines


def _rework_section(analysis) -> list[str]:
    rework = analysis.rework
    lines = ["## What gets done twice", ""]

    if not rework.case_count:
        return lines + ["No cases to check.", ""]

    lines.append(
        f"{rework.cases_with_any_rework} of {rework.case_count} cases "
        f"({_percent(rework.rework_rate)}) repeated at least one step."
    )
    lines.append("")

    surfaced = rework.unexpected()
    if not surfaced:
        lines.append("Nothing repeated that you had not already said was normal.")
        lines.append("")
        return lines

    lines.append("| Step | Cases repeating it | Rate | Extra times done |")
    lines.append("| --- | ---: | ---: | ---: |")
    for item in surfaced[:6]:
        lines.append(
            f"| {item.activity} | {item.cases_with_repeat} | "
            f"{_percent(item.repeat_rate)} | {item.extra_occurrences} |"
        )
    lines.append("")

    loops = sorted(rework.ping_pong.items(), key=lambda pair: -pair[1])[:3]
    if loops:
        described = "; ".join(
            f"back to **{came_back}** after **{went}** in {count} cases"
            for (went, came_back), count in loops
        )
        lines.append(f"Cases went {described}.")
        lines.append("")
    return lines


def _conformance_section(analysis) -> list[str]:
    result = analysis.conformance
    lines = ["## Against the flow you described", ""]

    if result.backend == "skipped":
        for note in result.notes:
            lines.append(note)
        lines.append("")
        return lines

    named = {
        "rules": "rules backend, which sorts each case into plain categories",
        "alignment": "alignment backend (pm4py), which computes a fitness score",
    }[result.backend]
    lines.append(f"Checked with the {named}.")
    lines.append("")
    lines.append("**You said the work goes:**")
    lines.append("")
    lines.append("> " + " → ".join(result.stated_flow))
    lines.append("")
    lines.append(
        f"{result.conforming_cases} of {result.case_count} cases "
        f"({_percent(result.conforming_share)}) followed it exactly."
    )
    if result.fitness is not None:
        lines.append("")
        lines.append(
            f"Average fitness across cases: **{result.fitness:.2f}**. A case scoring "
            "1.00 needs no repair to fit the model."
        )
    lines.append("")

    if result.most_common_variant:
        lines.append("**The most common path actually taken:**")
        lines.append("")
        lines.append("> " + " → ".join(result.most_common_variant))
        lines.append("")

    if result.deviation_counts:
        readable = {
            "missing_step": "a step in your flow never happened",
            "out_of_order": "steps happened in a different order",
            "illegal_repeat": "a step repeated that your flow does once",
            "unexpected_activity": "something happened that your flow does not mention",
            "unexplained_step": "a step happened where the flow does not allow it",
        }
        lines.append("| What differed | Cases |")
        lines.append("| --- | ---: |")
        for kind, count in sorted(
            result.deviation_counts.items(), key=lambda pair: -pair[1]
        ):
            lines.append(f"| {readable.get(kind, kind)} | {count} |")
        lines.append("")

    for note in result.notes:
        lines.append(f"> {note}")
        lines.append("")
    return lines


def _checklist(analysis) -> list[str]:
    log, performance = analysis.log, analysis.performance
    lines = [
        "## Check these before acting",
        "",
        "Every item below is something the data cannot settle and you can.",
        "",
        f"- [ ] Does **{log.case_count} cases** match roughly what you did in this "
        "period? A number well under what you expect usually means the export was "
        "filtered, or some cases are missing an id.",
        "- [ ] Is the most common path above the one you would have described? If "
        "not, the difference is the finding, not the process.",
    ]

    ranked = performance.bottlenecks(limit=1)
    if ranked:
        worst = ranked[0]
        lines.append(
            f"- [ ] Is the wait between **{worst.source}** and **{worst.target}** "
            "real waiting, or is it the gap before somebody enters the data? These "
            "look identical in an export and mean opposite things."
        )

    lines += [
        "- [ ] Do the timestamps mean what the config says — "
        f"**{analysis.config.timestamps.semantics}** — for every step, or does one "
        "of them get recorded at a different moment than the others?",
        f"- [ ] Are the cases counted as unfinished ({performance.open_cases}) "
        "genuinely still open, rather than finished in a way the data does not show?",
    ]

    if analysis.log.quality.unknown_activities:
        lines.append(
            "- [ ] The activities listed as unrecognised above: are they real steps "
            "worth keeping, or noise to drop?"
        )
    if analysis.rework.unexpected():
        first = analysis.rework.unexpected()[0].activity
        lines.append(
            f"- [ ] When **{first}** happens twice, is that a mistake being fixed, "
            "or the normal way that step works? If it is normal, add it to "
            "`repeatable` and this stops being flagged."
        )
    if analysis.conformance.model_suspect:
        lines.append(
            "- [ ] Read the stated flow above again. When almost nothing conforms, "
            "the description is wrong far more often than the process is."
        )

    lines.append("")
    return lines


def _next_steps(analysis) -> list[str]:
    lines = [
        "## What to look at next",
        "",
        "Suggestions, not instructions. Each one points back at a number above.",
        "",
    ]
    suggestions = []

    ranked = analysis.performance.bottlenecks(limit=1)
    if ranked and ranked[0].stat.enough:
        worst = ranked[0]
        suggestions.append(
            f"Most of the elapsed time sits between **{worst.source}** and "
            f"**{worst.target}** ({_hours(worst.stat.total, analysis.calendar)} "
            "across all cases). Watch a handful of cases through that gap and note "
            "what they are waiting on."
        )

    surfaced = analysis.rework.unexpected()
    if surfaced and surfaced[0].repeat_rate > 0.1:
        item = surfaced[0]
        suggestions.append(
            f"**{item.activity}** is done again in {_percent(item.repeat_rate)} of "
            "the cases that reach it. Look at a few of those and find what makes "
            "the first attempt not stick."
        )

    discovery = analysis.discovery
    if discovery.variants and len(discovery.variants) > 1:
        rare = sum(1 for variant in discovery.variants if variant.case_count == 1)
        if rare > len(discovery.variants) * 0.5:
            suggestions.append(
                f"{rare} paths were taken by exactly one case. A long tail like that "
                "is usually either genuine one-off handling or inconsistent "
                "recording, and it is worth knowing which."
            )

    if analysis.conformance.backend != "skipped" and not analysis.conformance.model_suspect:
        share = analysis.conformance.conforming_share
        if share < 0.9:
            suggestions.append(
                f"{_percent(1 - share)} of cases departed from the flow you "
                "described. The table above says how. Decide for each one whether "
                "the exception is a problem or just how the work really runs."
            )

    if not suggestions:
        suggestions.append(
            "Nothing in this run stands out as a problem worth chasing. Run it again "
            "on a longer period, or on a narrower slice, and see whether that holds."
        )

    lines += [f"{index}. {text}" for index, text in enumerate(suggestions, start=1)]
    lines.append("")
    lines.append(
        "Acting on any of these is stage 6 of PM², and this skill stops before it. "
        "Deciding what to change is yours."
    )
    lines.append("")
    return lines


def _refusal(analysis) -> str:
    readiness = analysis.readiness
    config = analysis.config
    lines = [
        f"# {config.process.name} — this export cannot be mined",
        "",
        f"Read from `{config.source.path}`.",
        "",
        "## Why",
        "",
    ]
    lines += [reason for reason in readiness.reasons]
    lines.append("")
    lines.append("## What would make it work")
    lines.append("")
    lines += [f"- {item}" for item in readiness.guidance]
    lines += [
        "",
        "No analysis was produced. Anything this skill reported from a file like "
        "this would be invented, and a confident wrong answer is worse than none.",
        "",
    ]
    if analysis.profile:
        lines.append("## What the file does contain")
        lines.append("")
        lines.append("| Column | Reads as | Filled | Distinct |")
        lines.append("| --- | --- | ---: | ---: |")
        for column in analysis.profile.columns:
            filled = _percent(1 - column.null_fraction)
            lines.append(
                f"| {column.name} | {column.kind} | {filled} | "
                f"{column.distinct_count} |"
            )
        lines.append("")
    return "\n".join(lines)


def build_report(analysis) -> str:
    """The whole findings report as one markdown document."""
    if not analysis.usable:
        return _refusal(analysis)

    lines: list[str] = []
    lines += _scope(analysis)
    lines += _data_section(analysis)
    lines += _flow_section(analysis)
    lines += _time_section(analysis)
    lines += _rework_section(analysis)
    lines += _conformance_section(analysis)
    lines += _checklist(analysis)
    lines += _next_steps(analysis)
    return "\n".join(lines)


def write_report(analysis, path) -> str:
    """Write the report to disk and hand back what was written."""
    from pathlib import Path

    text = build_report(analysis)
    Path(path).write_text(text, encoding="utf-8")
    return text
