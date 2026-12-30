"""Compare what happened against the way the user says the work should go.

Two backends behind one call. The rules backend needs nothing beyond pandas and
sorts each case into plain categories: a step missing, steps out of order, a
step repeated that should not repeat. The alignment backend needs pm4py and
gives a fitness number. pm4py can be hard to install, so everything has to work
without it. The report names whichever one ran.

Unfinished cases are not judged. A case still waiting for its last step has not
skipped it.

If the stated flow is wrong, nearly every case will look wrong too. When almost
nothing conforms, `model_suspect` is set and the report shows the most common
real path next to the stated one.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

MODEL_SUSPECT_SHARE = 0.2
MODEL_SUSPECT_MIN_CASES = 5
MAX_VARIANTS_FOR_ALIGNMENT = 200


@dataclass(frozen=True)
class Deviation:
    kind: str
    activity: str
    detail: str


@dataclass(frozen=True)
class CaseVerdict:
    case_id: str
    conforming: bool
    deviations: tuple[Deviation, ...] = ()
    fitness: float | None = None


@dataclass(frozen=True)
class Conformance:
    backend: str
    verdicts: tuple[CaseVerdict, ...] = ()
    deviation_counts: dict[str, int] = field(default_factory=dict)
    activity_deviations: dict[str, int] = field(default_factory=dict)
    fitness: float | None = None
    model_suspect: bool = False
    open_cases_not_judged: int = 0
    stated_flow: tuple[str, ...] = ()
    most_common_variant: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def case_count(self) -> int:
        return len(self.verdicts)

    @property
    def conforming_cases(self) -> int:
        return sum(1 for verdict in self.verdicts if verdict.conforming)

    @property
    def conforming_share(self) -> float:
        if not self.verdicts:
            return 0.0
        return self.conforming_cases / len(self.verdicts)

    def worst_cases(self, limit: int = 5) -> tuple[CaseVerdict, ...]:
        ranked = sorted(
            (verdict for verdict in self.verdicts if not verdict.conforming),
            key=lambda verdict: -len(verdict.deviations),
        )
        return tuple(ranked[:limit])


def describe_flow(normative) -> tuple[str, ...]:
    """The stated flow as a readable line of steps."""
    if normative is None:
        return ()
    described = []
    for step in normative.flow:
        if step.is_parallel:
            text = " and ".join(step.activities) + " (in either order)"
        else:
            text = step.activities[0]
        if step.optional:
            text += " (optional)"
        described.append(text)
    return tuple(described)


# --- the rules backend ------------------------------------------------------


def _mandatory_activities(normative) -> list[str]:
    return [
        name
        for step in normative.flow
        if not step.optional
        for name in step.activities
    ]


def _step_positions(normative) -> dict[str, int]:
    positions: dict[str, int] = {}
    for index, step in enumerate(normative.flow):
        for name in step.activities:
            positions.setdefault(name, index)
    return positions


def _judge_trace(case_id: str, sequence, normative) -> CaseVerdict:
    deviations: list[Deviation] = []
    known = normative.mentioned_activities()
    positions = _step_positions(normative)
    repeatable = set(normative.repeatable)
    counts = Counter(sequence)

    for name in _mandatory_activities(normative):
        if name not in counts:
            deviations.append(Deviation(
                "missing_step", name,
                f"'{name}' never happened, but the stated flow says it always does.",
            ))

    for name in sorted(set(sequence) - known):
        deviations.append(Deviation(
            "unexpected_activity", name,
            f"'{name}' happened, and the stated flow does not mention it.",
        ))

    for name, total in sorted(counts.items()):
        if total > 1 and name in known and name not in repeatable:
            deviations.append(Deviation(
                "illegal_repeat", name,
                f"'{name}' happened {total} times. The stated flow has it once, and "
                "it is not listed as repeatable.",
            ))

    first_seen = {}
    for index, name in enumerate(sequence):
        first_seen.setdefault(name, index)

    reported: set[tuple[str, str]] = set()
    for earlier, early_step in positions.items():
        for later, late_step in positions.items():
            if early_step >= late_step or earlier not in first_seen:
                continue
            if later not in first_seen:
                continue
            if first_seen[later] < first_seen[earlier]:
                pair = (later, earlier)
                if pair not in reported:
                    reported.add(pair)
                    deviations.append(Deviation(
                        "out_of_order", later,
                        f"'{later}' happened before '{earlier}', and the stated flow "
                        "has it the other way round.",
                    ))

    return CaseVerdict(case_id, not deviations, tuple(deviations))


def _check_with_rules(traces, normative) -> list[CaseVerdict]:
    return [
        _judge_trace(case_id, sequence, normative)
        for case_id, sequence in traces.items()
    ]


# --- the alignment backend --------------------------------------------------


def alignment_available() -> bool:
    try:
        import pm4py  # noqa: F401
    except Exception:
        return False
    return True


def to_process_tree(normative):
    """Compile the stated flow into a pm4py process tree.

    Each YAML form has one tree operator behind it: a plain step is a leaf,
    `optional:` is a choice against doing nothing, `parallel:` is a parallel
    block, and a repeatable activity is a loop that can come back round.
    """
    from pm4py.objects.process_tree.obj import Operator, ProcessTree

    def leaf(label, parent=None):
        return ProcessTree(label=label, parent=parent)

    def silent(parent=None):
        return ProcessTree(label=None, parent=parent)

    def node(operator, parent=None):
        return ProcessTree(operator=operator, parent=parent)

    repeatable = set(normative.repeatable)

    def build_activity(name, parent):
        if name not in repeatable:
            return leaf(name, parent)
        loop = node(Operator.LOOP, parent)
        loop.children.append(leaf(name, loop))
        loop.children.append(silent(loop))
        return loop

    root = node(Operator.SEQUENCE)
    for step in normative.flow:
        if step.is_parallel:
            block = node(Operator.PARALLEL)
            for name in step.activities:
                block.children.append(build_activity(name, block))
        else:
            block = build_activity(step.activities[0], None)

        if step.optional:
            choice = node(Operator.XOR, root)
            block.parent = choice
            choice.children.append(block)
            choice.children.append(silent(choice))
            root.children.append(choice)
        else:
            block.parent = root
            root.children.append(block)

    return root


def _check_with_alignment(traces, normative) -> tuple[list[CaseVerdict], float]:
    import pandas as pd
    import pm4py

    tree = to_process_tree(normative)
    net, initial, final = pm4py.convert_to_petri_net(tree)

    by_variant: dict[tuple[str, ...], list[str]] = {}
    for case_id, sequence in traces.items():
        by_variant.setdefault(tuple(sequence), []).append(case_id)

    verdicts: list[CaseVerdict] = []
    for sequence, cases in by_variant.items():
        frame = pd.DataFrame({
            "case:concept:name": ["v"] * len(sequence),
            "concept:name": list(sequence),
            "time:timestamp": pd.date_range(
                "2026-01-01", periods=len(sequence), freq="h"
            ),
        })
        result = pm4py.conformance_diagnostics_alignments(
            frame, net, initial, final
        )[0]
        fitness = float(result.get("fitness", 0.0))
        deviations = _deviations_from_moves(result.get("alignment", []))

        for case_id in cases:
            verdicts.append(CaseVerdict(
                case_id, fitness >= 1.0, deviations, fitness
            ))

    average = (
        sum(verdict.fitness for verdict in verdicts) / len(verdicts)
        if verdicts else 0.0
    )
    return verdicts, average


def _deviations_from_moves(moves) -> tuple[Deviation, ...]:
    deviations = []
    for move in moves:
        try:
            in_log, in_model = move
        except (TypeError, ValueError):
            continue
        if in_log == ">>" and in_model not in (">>", None):
            deviations.append(Deviation(
                "missing_step", str(in_model),
                f"The stated flow expects '{in_model}' here, and it is not in the "
                "log.",
            ))
        elif in_model == ">>" and in_log not in (">>", None):
            deviations.append(Deviation(
                "unexplained_step", str(in_log),
                f"'{in_log}' happened at a point the stated flow does not allow.",
            ))
    return tuple(deviations)


# --- picking a backend ------------------------------------------------------


def _choose_backend(requested, case_count, variant_count, max_cases):
    notes: list[str] = []

    if requested == "rules":
        return "rules", notes

    available = alignment_available()
    if requested == "alignment" and not available:
        notes.append(
            "Alignment was asked for, but pm4py is not installed, so the rules "
            "backend ran instead. Install it with: pip install pm4py"
        )
        return "rules", notes

    if requested == "auto" and not available:
        notes.append(
            "pm4py is not installed, so conformance ran on rules. That is a fair "
            "check and an easier one to read; a fitness score needs pm4py."
        )
        return "rules", notes

    if case_count > max_cases:
        notes.append(
            f"{case_count} cases is more than the {max_cases} allowed for "
            "alignment, which is slow at that size. The rules backend ran instead."
        )
        return "rules", notes

    if variant_count > MAX_VARIANTS_FOR_ALIGNMENT:
        notes.append(
            f"{variant_count} different paths is more than alignment is worth "
            "running on here. The rules backend ran instead."
        )
        return "rules", notes

    return "alignment", notes


def check(
    log,
    normative,
    backend: str = "auto",
    max_cases_for_alignment: int = 50_000,
    include_open: bool = False,
) -> Conformance:
    """Check an event log against a stated flow, or explain why it was skipped."""
    if normative is None:
        return Conformance(
            backend="skipped",
            notes=(
                "No normative flow was given, so there was nothing to check "
                "against. Discovery, timing and rework do not need one. To check "
                "conformance, write down the order the work is meant to happen in "
                "and put it in normative_flow.",
            ),
        )

    traces = log.traces()
    stated = describe_flow(normative)
    if not traces:
        return Conformance(
            backend="skipped",
            stated_flow=stated,
            notes=("The event log is empty, so there was nothing to check.",),
        )

    not_judged = 0
    if not include_open:
        finished = set(log.complete_cases())
        not_judged = len(traces) - len(finished)
        traces = {case: steps for case, steps in traces.items() if case in finished}
        if not traces:
            return Conformance(
                backend="skipped",
                stated_flow=stated,
                open_cases_not_judged=not_judged,
                notes=(
                    "No case in this export has finished, so there was nothing to "
                    "check against the flow yet. If some have, check cases.end_states "
                    "in the config.",
                ),
            )

    variants = Counter(tuple(sequence) for sequence in traces.values())
    chosen, notes = _choose_backend(
        backend, len(traces), len(variants), max_cases_for_alignment
    )

    fitness = None
    if chosen == "alignment":
        try:
            verdicts, fitness = _check_with_alignment(traces, normative)
        except Exception as failure:  # pm4py is optional and occasionally brittle
            notes.append(
                f"Alignment could not run ({failure.__class__.__name__}), so the "
                "rules backend ran instead."
            )
            chosen = "rules"
            verdicts, fitness = _check_with_rules(traces, normative), None
    else:
        verdicts = _check_with_rules(traces, normative)

    by_kind: Counter = Counter()
    by_activity: Counter = Counter()
    for verdict in verdicts:
        for kind in {deviation.kind for deviation in verdict.deviations}:
            by_kind[kind] += 1
        for activity in {deviation.activity for deviation in verdict.deviations}:
            by_activity[activity] += 1

    conforming = sum(1 for verdict in verdicts if verdict.conforming)
    share = conforming / len(verdicts) if verdicts else 0.0
    most_common = variants.most_common(1)[0][0] if variants else ()

    suspect = (
        len(verdicts) >= MODEL_SUSPECT_MIN_CASES and share < MODEL_SUSPECT_SHARE
    )
    if suspect:
        notes.append(
            f"Only {share:.0%} of cases follow the flow you described. Check the "
            "model first, because a description with one step wrong gives this same "
            "result. Compare it with the most common path above."
        )

    return Conformance(
        backend=chosen,
        verdicts=tuple(verdicts),
        deviation_counts=dict(by_kind),
        activity_deviations=dict(by_activity),
        fitness=fitness,
        model_suspect=suspect,
        open_cases_not_judged=not_judged,
        stated_flow=stated,
        most_common_variant=most_common,
        notes=tuple(notes),
    )
