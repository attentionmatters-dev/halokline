"""The pipeline from the command line to the stored file."""

import json
import os
import signal
from pathlib import Path
from typing import Any

import pytest

from evaluation import __main__ as cli
from evaluation import ollama, records
from tests.fake_ollama import LAST, FakeOllama, piece

HEAD = 'id = "x"\nversion = "1"\ncounting_rule = "r"\nprompt = "p"\n'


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


def test_nothing_covered_is_shown_as_zero(
    server: FakeOllama,
    runs: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["run"])
    answer_with(monkeypatch, "m", "m", "m", "")
    cli.main(["assess"])
    output = capsys.readouterr().out
    assert "Counting rule: Equivalent wording counts." in output
    assert "0/3 = 0%" in output


def test_assess_takes_the_latest_run_and_keeps_the_others(
    server: FakeOllama, runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli.main(["run"])
    cli.main(["run"])
    first, second = sorted(runs.iterdir())
    before = first.read_text(encoding="utf-8")
    answer_with(monkeypatch, "c", "c", "c", "")
    cli.main(["assess"])
    assert first.read_text(encoding="utf-8") == before
    assert json.loads(second.read_text(encoding="utf-8"))["score"]["recall"] == 1.0


def test_second_interrupt_does_not_lose_the_answer(
    server: FakeOllama, runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat, save = ollama.chat, records.save_new

    def interrupt(*_: object) -> None:
        os.kill(os.getpid(), signal.SIGINT)

    def interrupted_chat(model: str, prompt: str, settings: ollama.Settings, **_: Any) -> Any:
        return chat(model, prompt, settings, on_text=interrupt)

    def interrupted_save(*arguments: Any) -> Path:
        interrupt()
        return save(*arguments)

    monkeypatch.setattr(ollama, "chat", interrupted_chat)
    monkeypatch.setattr(records, "save_new", interrupted_save)
    assert cli.main(["run"]) == 1
    reply = stored(runs)["reply"]
    assert (reply["status"], reply["text"]) == (ollama.ABORTED, "Erste Frage. ")
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_answer_cannot_steer_the_terminal(
    server: FakeOllama, runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    server.stream = [piece("a\x1b[2Jb Art.\u00a050"), LAST]
    cli.main(["run"])
    output = capsys.readouterr().out
    assert "\x1b" not in output
    assert "Art. 50" in output
    assert stored(runs)["reply"]["text"] == "a\x1b[2Jb Art.\u00a050"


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
    [
        'id = "x"',
        HEAD + 'reference = "R1"',
        HEAD + '[[reference]]\nid = "R1"',
        HEAD.replace("x", "a/b") + '[[reference]]\nid = "R1"\ncriterion = "c"',
        HEAD + 'checked = 2026-12-29\n[[reference]]\nid = "R1"\ncriterion = "c"',
    ],
)
def test_damaged_case_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "case.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="case.toml"):
        records.load_case(path)
