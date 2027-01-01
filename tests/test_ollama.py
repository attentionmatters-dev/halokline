"""Client for the local Ollama server."""

import pytest

from evaluation import ollama
from tests.fake_ollama import LAST, FakeOllama, piece

SETTINGS = ollama.Settings()


def ask() -> ollama.Reply:
    return ollama.chat("qwen2.5:3b", "Frage?", SETTINGS)


def test_complete_answer_with_statistics(server: FakeOllama) -> None:
    seen: list[str] = []
    reply = ollama.chat("qwen2.5:3b", "Frage?", SETTINGS, on_text=seen.append)
    assert (reply.text, reply.status) == ("Erste Frage. Zweite Frage.", ollama.COMPLETE)
    assert "".join(seen) == reply.text
    assert (reply.prompt_tokens, reply.answer_tokens) == (180, 42)
    assert (reply.total_seconds, reply.load_seconds) == (5.0, 1.25)
    assert (reply.prompt_seconds, reply.answer_seconds) == (0.75, 3.0)
    assert reply.error is None


def test_request_carries_model_prompt_and_settings(server: FakeOllama) -> None:
    ask()
    assert server.requests == [
        {
            "path": "/api/chat",
            "body": {
                "model": "qwen2.5:3b",
                "messages": [{"role": "user", "content": "Frage?"}],
                "stream": True,
                "truncate": False,
                "shift": False,
                "options": {"temperature": 0.0, "seed": 42, "num_ctx": 8192, "num_predict": 2048},
            },
        }
    ]


@pytest.mark.parametrize(
    ("stream", "status", "text"),
    [
        ([piece("Erste"), LAST | {"done_reason": "length"}], ollama.TRUNCATED, "Erste"),
        ([LAST], ollama.EMPTY, ""),
        ([piece(" \n"), LAST], ollama.EMPTY, " \n"),
        ([piece("Erste")], ollama.FAILED, "Erste"),
        ([piece("Erste"), {"error": "out of memory"}], ollama.FAILED, "Erste"),
    ],
)
def test_other_endings_are_not_complete(
    server: FakeOllama, stream: list[dict[str, object]], status: str, text: str
) -> None:
    server.stream = stream
    reply = ask()
    assert (reply.status, reply.text) == (status, text)


def test_stop_by_the_user_keeps_the_text(server: FakeOllama) -> None:
    def stop(_: str) -> None:
        raise KeyboardInterrupt

    reply = ollama.chat("qwen2.5:3b", "Frage?", SETTINGS, on_text=stop)
    assert (reply.status, reply.text) == (ollama.ABORTED, "Erste Frage. ")


def test_refused_request_is_a_failure_with_the_reason(server: FakeOllama) -> None:
    server.chat_status, server.stream = 400, [{"error": "input exceeds context length"}]
    reply = ask()
    assert reply.status == ollama.FAILED
    assert "input exceeds context length" in str(reply.error)


def test_model_is_identified_by_its_digest(server: FakeOllama) -> None:
    assert ollama.identify("qwen2.5:3b") == {
        "name": "qwen2.5:3b",
        "digest": "abc123def4567890",
        "parameter_size": "3.1B",
        "quantization": "Q4_K_M",
        "ollama_version": "0.0.1",
    }


def test_absent_and_cloud_models_are_refused(server: FakeOllama) -> None:
    with pytest.raises(ollama.OllamaError, match="ollama pull other:latest"):
        ollama.identify("other")
    server.models.append({"name": "big:cloud", "remote_host": "https://ollama.com:443"})
    with pytest.raises(ollama.OllamaError, match="does not run on this computer"):
        ollama.identify("big:cloud")


def test_server_that_does_not_run_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ollama, "BASE_URL", "http://127.0.0.1:1")
    with pytest.raises(ollama.OllamaError, match="not reachable"):
        ollama.identify("qwen2.5:3b")


def test_settings_leave_room_for_the_prompt() -> None:
    with pytest.raises(ValueError, match="num_predict"):
        ollama.Settings(num_ctx=1000, num_predict=1000)


def test_proxy_settings_are_ignored(server: FakeOllama, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    assert ask().status == ollama.COMPLETE
