"""Client for the chat API of a local Ollama server.

The address is fixed to this computer and proxies are ignored, so no prompt
leaves it. Models that Ollama forwards to its cloud service are refused.
"""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from typing import Any

BASE_URL = "http://127.0.0.1:11434"
# Longest silence between two pieces of the answer; loading the model counts too.
TIMEOUT_SECONDS = 600

COMPLETE = "complete"
TRUNCATED = "truncated"
EMPTY = "empty"
ABORTED = "aborted"
FAILED = "failed"


class OllamaError(RuntimeError):
    """The server cannot be used or refused the request."""


@dataclass(frozen=True)
class Settings:
    temperature: float = 0.0
    seed: int = 42
    num_ctx: int = 8192
    num_predict: int = 2048

    def __post_init__(self) -> None:
        if not 0 < self.num_predict < self.num_ctx:
            raise ValueError("num_predict must be positive and smaller than num_ctx")


@dataclass
class Reply:
    """The answer with its status. Fields the server did not report stay None."""

    text: str = ""
    status: str = FAILED
    done_reason: str | None = None
    error: str | None = None
    prompt_tokens: int | None = None
    answer_tokens: int | None = None
    total_seconds: float | None = None
    load_seconds: float | None = None
    prompt_seconds: float | None = None
    answer_seconds: float | None = None
    wall_clock_seconds: float = 0.0


def _open(path: str, payload: dict[str, Any] | None = None) -> Any:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        BASE_URL + path, data=data, headers={"Content-Type": "application/json"}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        return opener.open(request, timeout=TIMEOUT_SECONDS)
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace").strip()
        raise OllamaError(f"Ollama answered with HTTP {error.code}: {body}") from error
    except OSError as error:
        raise OllamaError(
            f"Ollama is not reachable at {BASE_URL}; start it first ({error})"
        ) from error


def _get(path: str) -> dict[str, Any]:
    with _open(path) as response:
        content = json.load(response)
    if not isinstance(content, dict):
        raise OllamaError(f"unexpected answer to {path}")
    return content


def identify(model: str) -> dict[str, Any]:
    """Return what identifies the installed model; the digest names its exact weights."""
    version = _get("/api/version").get("version")
    wanted = model if ":" in model else f"{model}:latest"
    installed = _get("/api/tags").get("models") or []
    entry = next((item for item in installed if item.get("name") == wanted), None)
    if entry is None:
        raise OllamaError(f"model {wanted} is not installed; run: ollama pull {wanted}")
    if entry.get("remote_host") or entry.get("remote_model"):
        raise OllamaError(f"model {wanted} does not run on this computer; choose a local model")
    details = entry.get("details") or {}
    return {
        "name": wanted,
        "digest": entry.get("digest"),
        "parameter_size": details.get("parameter_size"),
        "quantization": details.get("quantization_level"),
        "ollama_version": version,
    }


def _status(done_reason: str | None, text: str) -> str:
    if done_reason != "stop":
        return TRUNCATED
    return COMPLETE if text.strip() else EMPTY


def _seconds(nanoseconds: int | None) -> float | None:
    return None if nanoseconds is None else round(nanoseconds / 1e9, 3)


def _finish(reply: Reply, last: dict[str, Any]) -> None:
    """Take over the statistics of the last message."""
    reply.done_reason = last.get("done_reason")
    reply.status = _status(reply.done_reason, reply.text)
    reply.prompt_tokens = last.get("prompt_eval_count")
    reply.answer_tokens = last.get("eval_count")
    reply.total_seconds = _seconds(last.get("total_duration"))
    reply.load_seconds = _seconds(last.get("load_duration"))
    reply.prompt_seconds = _seconds(last.get("prompt_eval_duration"))
    reply.answer_seconds = _seconds(last.get("eval_duration"))


def _messages(response: Any) -> Iterator[dict[str, Any]]:
    for line in response:
        if not line.strip():
            continue
        message = json.loads(line)
        if "error" in message:
            raise OllamaError(str(message["error"]))
        yield message


def chat(
    model: str,
    prompt: str,
    settings: Settings,
    on_text: Callable[[str], None] = lambda _: None,
) -> Reply:
    """Ask once, without history. Whatever arrived before a problem is kept."""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        # Fail or stop at the context limit instead of silently dropping text.
        "truncate": False,
        "shift": False,
        "options": asdict(settings),
    }
    reply = Reply()
    started = time.monotonic()
    try:
        with _open("/api/chat", payload) as response:
            for message in _messages(response):
                piece = (message.get("message") or {}).get("content") or ""
                reply.text += piece
                on_text(piece)
                if message.get("done"):
                    _finish(reply, message)
                    break
            else:
                reply.error = "the connection ended before the answer was finished"
    except KeyboardInterrupt:
        reply.status, reply.error = ABORTED, "stopped by the user"
    except (OllamaError, OSError, ValueError, http.client.HTTPException) as error:
        reply.status, reply.error = FAILED, str(error) or type(error).__name__
    reply.wall_clock_seconds = round(time.monotonic() - started, 3)
    return reply
