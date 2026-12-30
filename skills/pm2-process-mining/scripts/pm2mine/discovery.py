"""Find the paths cases actually take.

Two views of the same log. Variants answer "how many different ways does this
process run, and which is normal?". The directly-follows graph answers "what
tends to come after what?". Neither invents anything: both are counts.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Variant:
    """One distinct path through the process, and the cases that took it."""

    sequence: tuple[str, ...]
    cases: tuple[str, ...]
    share: float

    @property
    def case_count(self) -> int:
        return len(self.cases)

    @property
    def length(self) -> int:
        return len(self.sequence)


@dataclass(frozen=True)
class Discovery:
    variants: tuple[Variant, ...] = ()
    edge_cases: dict[tuple[str, str], int] = field(default_factory=dict)
    edge_events: dict[tuple[str, str], int] = field(default_factory=dict)
    start_activities: dict[str, int] = field(default_factory=dict)
    end_activities: dict[str, int] = field(default_factory=dict)
    activity_events: dict[str, int] = field(default_factory=dict)
    activity_cases: dict[str, int] = field(default_factory=dict)
    case_count: int = 0

    def covering(self, share: float) -> tuple[Variant, ...]:
        """The most common variants, down to where they cover `share` of cases."""
        taken: list[Variant] = []
        running = 0.0
        for variant in self.variants:
            taken.append(variant)
            running += variant.share
            if running >= share:
                break
        return tuple(taken)

    def edges_by_case_frequency(self) -> list[tuple[tuple[str, str], int]]:
        return sorted(self.edge_cases.items(), key=lambda item: (-item[1], item[0]))


def discover(log) -> Discovery:
    """Count variants and directly-follows edges over an event log."""
    traces = log.traces()
    if not traces:
        return Discovery()

    grouped: dict[tuple[str, ...], list[str]] = {}
    for case_id, sequence in traces.items():
        grouped.setdefault(tuple(sequence), []).append(case_id)

    case_count = len(traces)
    variants = tuple(
        Variant(sequence=sequence, cases=tuple(cases), share=len(cases) / case_count)
        for sequence, cases in sorted(
            grouped.items(), key=lambda item: (-len(item[1]), item[0])
        )
    )

    edge_events: Counter = Counter()
    edge_cases: Counter = Counter()
    starts: Counter = Counter()
    ends: Counter = Counter()
    activity_events: Counter = Counter()
    activity_cases: Counter = Counter()

    for sequence in traces.values():
        if not sequence:
            continue
        starts[sequence[0]] += 1
        ends[sequence[-1]] += 1
        activity_events.update(sequence)
        activity_cases.update(set(sequence))

        pairs = list(zip(sequence, sequence[1:]))
        edge_events.update(pairs)
        edge_cases.update(set(pairs))

    return Discovery(
        variants=variants,
        edge_cases=dict(edge_cases),
        edge_events=dict(edge_events),
        start_activities=dict(starts),
        end_activities=dict(ends),
        activity_events=dict(activity_events),
        activity_cases=dict(activity_cases),
        case_count=case_count,
    )
