"""Coverage of the reference items. Deterministic, no model involved.

Recall says how many reference items an answer covers. It says nothing about
precision, factual correctness or the validity of citations.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

COVERED = "covered"
MISSING = "missing"
UNREVIEWED = "unreviewed"
LABELS = (COVERED, MISSING, UNREVIEWED)


@dataclass(frozen=True)
class Score:
    """``recall`` is None unless the answer is complete and every item is reviewed."""

    covered: int
    missing: int
    unreviewed: int
    total: int
    recall: float | None
    not_scored_because: str | None


def score(
    reference_ids: Sequence[str], labels: Mapping[str, str], *, answer_complete: bool
) -> Score:
    """Count the labels of one answer; raise ValueError if they do not fit the reference."""
    if not reference_ids:
        raise ValueError("the reference has no items")
    if len(set(reference_ids)) != len(reference_ids):
        raise ValueError("the reference has duplicate ids")
    if set(labels) != set(reference_ids):
        absent = sorted(set(reference_ids) - set(labels))
        unknown = sorted(set(labels) - set(reference_ids))
        raise ValueError(f"labels do not match the reference: absent {absent}, unknown {unknown}")
    invalid = sorted(key for key, label in labels.items() if label not in LABELS)
    if invalid:
        raise ValueError(f"invalid label for {invalid}; allowed: {', '.join(LABELS)}")

    values = list(labels.values())
    covered, unreviewed = values.count(COVERED), values.count(UNREVIEWED)
    total = len(reference_ids)
    reason = None
    if not answer_complete:
        reason = "the answer is not complete"
    elif unreviewed:
        reason = f"{unreviewed} of {total} reference items are unreviewed"
    return Score(
        covered=covered,
        missing=values.count(MISSING),
        unreviewed=unreviewed,
        total=total,
        recall=None if reason else covered / total,
        not_scored_because=reason,
    )
