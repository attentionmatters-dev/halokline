"""Fixtures: a local stand-in for Ollama and a folder of its own for runs."""

import threading
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from evaluation import ollama, records
from tests.fake_ollama import FakeOllama, handler


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeOllama]:
    fake = FakeOllama()
    http = ThreadingHTTPServer(("127.0.0.1", 0), handler(fake))
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(ollama, "BASE_URL", f"http://127.0.0.1:{http.server_port}")
    yield fake
    http.shutdown()
    http.server_close()


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Folder for runs, so that tests never touch real ones."""
    monkeypatch.setattr(records, "RUNS", tmp_path / "runs")
    return tmp_path / "runs"
