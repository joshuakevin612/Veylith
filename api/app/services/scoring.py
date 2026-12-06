"""Health score and the new/existing/fixed diff between scans. Owner: Dev A."""

from collections import Counter
from collections.abc import Iterable

WEIGHTS = {"critical": 25, "high": 10, "medium": 4, "low": 1}


def score(counts: dict[str, int]) -> int:
    """100 - (25*critical + 10*high + 4*medium + 1*low), floored at 0."""
    return max(0, 100 - sum(WEIGHTS[s] * counts.get(s, 0) for s in WEIGHTS))


def grade(value: int) -> str:
    for letter, floor in (("A", 90), ("B", 80), ("C", 70), ("D", 60)):
        if value >= floor:
            return letter
    return "F"


def classify(current: Iterable[str], previous: Iterable[str]) -> tuple[list[str], Counter[str]]:
    """States for `current` fingerprints, in order, plus the previous ones now gone (fixed).

    Works as a multiset, so three identical findings minus one leaves two "existing".
    """
    remaining = Counter(previous)
    states: list[str] = []
    for fp in current:
        if remaining[fp] > 0:
            remaining[fp] -= 1
            states.append("existing")
        else:
            states.append("new")
    return states, +remaining
