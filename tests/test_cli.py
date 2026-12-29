"""The pipeline from the command line to the stored file."""

import json
from pathlib import Path
from typing import Any

import pytest

from evaluation import __main__ as cli
from evaluation import ollama, records
from tests.fake_ollama import LAST, FakeOllama, piece


def stored(runs: Path) -> dict[str, Any]:
    (path,) = runs.iterdir()
    content: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return content


def answer_with(monkeypatch: pytest.MonkeyPatch, *answers: str) -> None:
    given = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(given))


def test_case_matches_the_agreed_reference() -> None:
    case = records.load_case(records.DEFAULT_CASE)
    assert [item["id"] for item in case["reference"]] == ["R1", "R2", "R3"]
    assert len(case["sha256"]) == 64
    assert "Artikel 50" not in case["prompt"]


def test_run_stores_everything_and_scores_nothing(
    server: FakeOllama, runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["run", "--seed", "7"]) == 0
    record = stored(runs)
    assert record["model"]["digest"] == "abc123def4567890"
    assert record["settings"]["seed"] == 7
    assert record["case"]["prompt"] == server.requests[0]["body"]["messages"][0]["content"]
    assert (record["reply"]["answer_tokens"], record["reply"]["load_seconds"]) == (42, 1.25)
    assert set(record["assessment"]["labels"].values()) == {"unreviewed"}
    assert record["score"]["recall"] is None
    assert "not scored, 3 of 3 reference items are unreviewed" in capsys.readouterr().out


def test_assessment_is_stored_and_can_be_corrected(
    server: FakeOllama,
    runs: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["run"])
    answer_with(monkeypatch, "c", "x", "m", "c", "Wrong article cited")
    assert cli.main(["assess"]) == 0
    assert stored(runs)["score"]["recall"] == pytest.approx(2 / 3)

    answer_with(monkeypatch, "", "u", "", "")
    assert cli.main(["assess"]) == 0
    record = stored(runs)
    assert record["assessment"]["labels"] == {"R1": "covered", "R2": "unreviewed", "R3": "covered"}
    assert record["assessment"]["note"] == "Wrong article cited"
    assert record["score"]["recall"] is None

    capsys.readouterr()
    assert cli.main(["show"]) == 0
    output = capsys.readouterr().out
    assert "Wrong article cited" in output
    assert "not scored, 1 of 3" in output


def test_truncated_answer_is_kept_but_cannot_be_assessed(
    server: FakeOllama, runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    server.stream = [piece("Erste"), LAST | {"done_reason": "length"}]
    assert cli.main(["run"]) == 1
    before = stored(runs)
    assert (before["reply"]["status"], before["reply"]["text"]) == (ollama.TRUNCATED, "Erste")
    assert cli.main(["assess"]) == 1
    assert "Only a complete answer can be assessed" in capsys.readouterr().out
    assert stored(runs) == before


def test_interrupted_assessment_changes_nothing(
    server: FakeOllama, runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli.main(["run"])
    before = stored(runs)

    def stop(_: str) -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", stop)
    assert cli.main(["assess"]) == 2
    assert stored(runs) == before


def test_answer_cannot_steer_the_terminal(
    server: FakeOllama, runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    server.stream = [piece("a\x1b[2Jb"), LAST]
    cli.main(["run"])
    assert "\x1b" not in capsys.readouterr().out
    assert stored(runs)["reply"]["text"] == "a\x1b[2Jb"


def test_errors_are_short_messages(
    server: FakeOllama, runs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["run", "--model", "other"]) == 2
    assert "ollama pull other:latest" in capsys.readouterr().err
    assert cli.main(["show"]) == 2
    assert "there is no run yet" in capsys.readouterr().err
    foreign = tmp_path / "foreign.json"
    foreign.write_text("[]", encoding="utf-8")
    assert cli.main(["show", str(foreign)]) == 2
    assert not runs.exists()


@pytest.mark.parametrize(
    "content",
    ['id = "x"', 'id = "x"\nversion = "1"\nprompt = "p"\n[[reference]]\nid = "R1"'],
)
def test_damaged_case_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "case.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="case.toml"):
        records.load_case(path)
