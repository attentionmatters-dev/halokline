"""Scoring of manual labels."""

import json
from pathlib import Path

import pytest

from evaluation import scoring

IDS = ["R1", "R2", "R3"]
FIXTURE = Path(__file__).parent / "fixtures" / "exploratory-labels.json"


def labels(*values: str) -> dict[str, str]:
    return dict(zip(IDS, values, strict=True))


def test_reported_exploratory_runs_are_reproduced() -> None:
    runs = json.loads(FIXTURE.read_text(encoding="utf-8"))["runs"]
    assert len(runs) == 3
    for run in runs:
        result = scoring.score(IDS, run["labels"], answer_complete=True)
        assert (result.covered, result.total, result.recall) == (3, 3, 1.0)


def test_missing_item_lowers_recall_and_result_is_deterministic() -> None:
    given = labels("covered", "missing", "covered")
    result = scoring.score(IDS, given, answer_complete=True)
    assert (result.covered, result.missing, result.total) == (2, 1, 3)
    assert result.recall == pytest.approx(2 / 3)
    assert scoring.score(IDS, dict(reversed(given.items())), answer_complete=True) == result


def test_nothing_covered_is_zero_and_not_unscored() -> None:
    result = scoring.score(IDS, labels("missing", "missing", "missing"), answer_complete=True)
    assert result.recall == 0.0
    assert result.not_scored_because is None


def test_unreviewed_item_prevents_a_score() -> None:
    given = labels("covered", "covered", "unreviewed")
    result = scoring.score(IDS, given, answer_complete=True)
    assert result.recall is None
    assert (result.missing, result.unreviewed) == (0, 1)
    assert result.not_scored_because == "1 of 3 reference items are unreviewed"


def test_incomplete_answer_prevents_a_score() -> None:
    given = labels("covered", "covered", "covered")
    result = scoring.score(IDS, given, answer_complete=False)
    assert result.recall is None
    assert result.not_scored_because == "the answer is not complete"


@pytest.mark.parametrize(
    ("ids", "given", "message"),
    [
        ([], {}, "no items"),
        (["R1", "R1"], {"R1": "covered"}, "duplicate"),
        (IDS, {"R1": "covered", "R2": "covered"}, "absent .'R3'."),
        (["R1"], {"R1": "covered", "R9": "covered"}, "unknown .'R9'."),
        (["R1"], {"R1": "yes"}, "invalid label"),
    ],
)
def test_malformed_input_is_rejected(ids: list[str], given: dict[str, str], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        scoring.score(ids, given, answer_complete=True)
