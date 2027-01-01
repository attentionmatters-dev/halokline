"""Test cases and the record of a run: one JSON file per run."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tomllib
from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evaluation import ollama, scoring

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASE = ROOT / "evaluation" / "cases" / "transparency-chatbot.toml"
# Ignored by git: answers are published only after a deliberate decision.
RUNS = ROOT / "artifacts" / "private" / "runs"
SCHEMA_VERSION = 1

Record = dict[str, Any]


def load_case(path: Path) -> Record:
    """Read a test case; the hash shows later whether prompt or reference were changed."""
    content = path.read_bytes()
    case: Record = tomllib.loads(content.decode("utf-8"))
    for key in ("id", "version", "counting_rule", "prompt", "reference"):
        if not case.get(key):
            raise ValueError(f"{path.name}: {key} is missing")
    if not re.fullmatch(r"[A-Za-z0-9-]+", str(case["id"])):
        raise ValueError(f"{path.name}: id may contain letters, digits and hyphens only")
    if not isinstance(case["reference"], list):
        raise ValueError(f"{path.name}: reference must be a list of items")
    for item in case["reference"]:
        if not isinstance(item, dict) or not item.get("id") or not item.get("criterion"):
            raise ValueError(f"{path.name}: every reference item needs id and criterion")
        item["criterion"] = item["criterion"].strip()
    case["prompt"] = case["prompt"].strip()
    case["counting_rule"] = case["counting_rule"].strip()
    ids = [item["id"] for item in case["reference"]]
    scoring.score(ids, dict.fromkeys(ids, scoring.UNREVIEWED), answer_complete=False)
    try:
        json.dumps(case)
    except TypeError as error:
        raise ValueError(f"{path.name}: write dates and times in quotes") from error
    return case | {"sha256": hashlib.sha256(content).hexdigest()}


def code_revision() -> str | None:
    """Commit of the code, marked if tracked or new files differ from it."""
    try:
        commit, changes = (
            subprocess.run(
                ["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout.strip()
            for arguments in (["rev-parse", "HEAD"], ["status", "--porcelain"])
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{commit}-modified" if changes else commit


def new_record(
    case: Record,
    model: Record,
    settings: ollama.Settings,
    reply: ollama.Reply,
    started: datetime,
    revision: str | None,
) -> Record:
    record: Record = {
        "schema_version": SCHEMA_VERSION,
        "started_at": started.astimezone(UTC).isoformat(timespec="seconds"),
        "code_revision": revision,
        "case": case,
        "model": model,
        "settings": asdict(settings),
        "reply": asdict(reply),
    }
    return assessed(record, dict.fromkeys(reference_ids(record), scoring.UNREVIEWED), "")


def reference_ids(record: Record) -> list[str]:
    return [item["id"] for item in record["case"]["reference"]]


def is_complete(record: Record) -> bool:
    return bool(record["reply"]["status"] == ollama.COMPLETE)


def compute_score(record: Record) -> scoring.Score:
    return scoring.score(
        reference_ids(record),
        record["assessment"]["labels"],
        answer_complete=is_complete(record),
    )


def assessed(record: Record, labels: Mapping[str, str], note: str) -> Record:
    """Return the record with these labels and the score that follows from them."""
    reviewed = any(label != scoring.UNREVIEWED for label in labels.values())
    result = record | {
        "assessment": {
            "method": "manual",
            "assessed_at": datetime.now(UTC).isoformat(timespec="seconds") if reviewed else None,
            "labels": dict(labels),
            "note": note,
        }
    }
    return result | {"score": asdict(compute_score(result))}


def _dump(record: Record) -> str:
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n"


def save_new(record: Record, started: datetime, folder: Path) -> Path:
    """Write a new file; an existing run is never overwritten."""
    folder.mkdir(parents=True, exist_ok=True)
    model = re.sub(r"[^A-Za-z0-9.]+", "-", record["model"]["name"])
    stamp = started.astimezone(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / f"{stamp}-{record['case']['id']}-{model}.json"
    content = _dump(record)
    with path.open("x", encoding="utf-8") as file:
        file.write(content)
    return path


def update(path: Path, record: Record) -> None:
    """Replace the file in one step, so that an interruption cannot damage it."""
    partial = path.with_suffix(".partial")
    partial.write_text(_dump(record), encoding="utf-8")
    os.replace(partial, path)


def load(path: Path) -> Record:
    record: Record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"{path.name} is not a run of schema version {SCHEMA_VERSION}")
    return record


def latest(folder: Path) -> Path:
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ValueError("there is no run yet; start one with: run")
    return files[-1]
