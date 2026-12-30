"""Find the work that gets done more than once.

Repetition is not automatically waste. A shop that orders parts twice because a
second thing broke is working normally. That is what `repeatable` in the config
is for: it separates the repeats the user expects from the ones worth asking
about.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ActivityRework:
    activity: str
    cases_containing: int
    cases_with_repeat: int
    extra_occurrences: int
    self_loops: int
    expected: bool = False

    @property
    def repeat_rate(self) -> float:
        """Share of the cases that reach this step and then do it again."""
        if not self.cases_containing:
            return 0.0
        return self.cases_with_repeat / self.cases_containing


@dataclass(frozen=True)
class Rework:
    activities: tuple[ActivityRework, ...] = ()
    ping_pong: dict[tuple[str, str], int] = field(default_factory=dict)
    case_count: int = 0
    cases_with_any_rework: int = 0

    @property
    def rework_rate(self) -> float:
        if not self.case_count:
            return 0.0
        return self.cases_with_any_rework / self.case_count

    def activity(self, name: str) -> ActivityRework:
        for item in self.activities:
            if item.activity == name:
                return item
        raise KeyError(f"'{name}' does not appear in this log")

    def unexpected(self) -> tuple[ActivityRework, ...]:
        """Repeats the user did not say were normal."""
        return tuple(
            item for item in self.activities
            if item.cases_with_repeat and not item.expected
        )


def find_rework(log, repeatable=()) -> Rework:
    """Count repeats, self-loops and back-and-forth over an event log."""
    traces = log.traces()
    if not traces:
        return Rework()

    containing: Counter = Counter()
    repeated: Counter = Counter()
    extras: Counter = Counter()
    self_loops: Counter = Counter()
    ping_pong: Counter = Counter()
    cases_with_any = 0

    for sequence in traces.values():
        counts = Counter(sequence)
        containing.update(counts.keys())

        repeats = {name: total for name, total in counts.items() if total > 1}
        if repeats:
            cases_with_any += 1
        for name, total in repeats.items():
            repeated[name] += 1
            extras[name] += total - 1

        for first, second in zip(sequence, sequence[1:]):
            if first == second:
                self_loops[first] += 1

        seen_returns = set()
        for first, second, third in zip(sequence, sequence[1:], sequence[2:]):
            if first == third and first != second:
                seen_returns.add((second, first))
        for pair in seen_returns:
            ping_pong[pair] += 1

    activities = tuple(
        sorted(
            (
                ActivityRework(
                    activity=name,
                    cases_containing=containing[name],
                    cases_with_repeat=repeated.get(name, 0),
                    extra_occurrences=extras.get(name, 0),
                    self_loops=self_loops.get(name, 0),
                    expected=name in set(repeatable),
                )
                for name in containing
            ),
            key=lambda item: (-item.extra_occurrences, item.activity),
        )
    )

    return Rework(
        activities=activities,
        ping_pong=dict(ping_pong),
        case_count=len(traces),
        cases_with_any_rework=cases_with_any,
    )
