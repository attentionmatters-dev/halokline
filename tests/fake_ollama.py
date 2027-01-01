"""A stand-in for the Ollama server that speaks real HTTP."""

import json
from http.server import BaseHTTPRequestHandler
from typing import Any

LAST = {
    "message": {"role": "assistant", "content": ""},
    "done": True,
    "done_reason": "stop",
    "total_duration": 5_000_000_000,
    "load_duration": 1_250_000_000,
    "prompt_eval_count": 180,
    "prompt_eval_duration": 750_000_000,
    "eval_count": 42,
    "eval_duration": 3_000_000_000,
}


def piece(text: str) -> dict[str, Any]:
    return {"message": {"role": "assistant", "content": text}, "done": False}


class FakeOllama:
    def __init__(self) -> None:
        self.models: list[dict[str, Any]] = [
            {
                "name": "qwen2.5:3b",
                "digest": "abc123def4567890",
                "details": {"parameter_size": "3.1B", "quantization_level": "Q4_K_M"},
            }
        ]
        self.stream: list[dict[str, Any]] = [piece("Erste Frage. "), piece("Zweite Frage."), LAST]
        self.chat_status = 200
        self.requests: list[dict[str, Any]] = []


def handler(fake: FakeOllama) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, lines: list[dict[str, Any]]) -> None:
            self.send_response(status)
            self.end_headers()
            for line in lines:
                self.wfile.write(json.dumps(line).encode() + b"\n")

        def do_GET(self) -> None:
            known: dict[str, dict[str, Any]] = {
                "/api/version": {"version": "0.0.1"},
                "/api/tags": {"models": fake.models},
            }
            self.reply(200, [known[self.path]])

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            fake.requests.append({"path": self.path, "body": json.loads(body)})
            self.reply(fake.chat_status, fake.stream)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    return Handler
