"""Command line of the evaluation pipeline: run, assess, show.

Usage: uv run python -m evaluation {run,assess,show} [--help]
"""

from __future__ import annotations

import argparse
import signal
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from evaluation import ollama, records, scoring

ANSWERS = {"c": scoring.COVERED, "m": scoring.MISSING, "u": scoring.UNREVIEWED}


def printable(text: str) -> str:
    """Drop control characters: the answer of a model must not steer the terminal."""
    text = text.replace("\N{NO-BREAK SPACE}", " ").replace("\N{NARROW NO-BREAK SPACE}", " ")
    return "".join(char for char in text if char in "\n\t" or char.isprintable())


def _value(value: object, unit: str = "") -> str:
    return "not reported" if value is None else f"{value}{unit}"


def report(record: records.Record) -> str:
    """Summarise a run. The score is computed again from the labels."""
    reply, model, result = record["reply"], record["model"], records.compute_score(record)
    lines = [
        f"Case:         {record['case']['id']}, version {record['case']['version']}",
        f"Model:        {model['name']} ({_value(model['quantization'])}, "
        f"digest {_value(model['digest'])[:12]})",
        f"Answer:       {reply['status']}" + (f" ({reply['error']})" if reply["error"] else ""),
        f"Tokens:       prompt {_value(reply['prompt_tokens'])}, "
        f"answer {_value(reply['answer_tokens'])}",
        f"Time:         {reply['wall_clock_seconds']} s measured here; Ollama reports "
        f"total {_value(reply['total_seconds'], ' s')}, "
        f"of which loading {_value(reply['load_seconds'], ' s')}",
    ]
    labels = record["assessment"]["labels"]
    lines += [f"{key + ':':<14}{labels[key]}" for key in records.reference_ids(record)]
    if result.recall is None:
        lines.append(f"Recall:       not scored, {result.not_scored_because}")
    else:
        lines.append(f"Recall:       {result.covered}/{result.total} = {result.recall:.0%}")
        lines.append("Recall covers the reference items only, not whether the answer is correct.")
    return printable("\n".join(lines))


@contextmanager
def single_interrupt() -> Iterator[None]:
    """Let only the first Ctrl+C through, so that a second one cannot prevent saving."""

    def stop(*_: object) -> None:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGINT, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


def run(arguments: argparse.Namespace) -> int:
    case = records.load_case(arguments.case)
    settings = ollama.Settings(
        temperature=arguments.temperature,
        seed=arguments.seed,
        num_ctx=arguments.num_ctx,
        num_predict=arguments.num_predict,
    )
    model = ollama.identify(arguments.model)
    print(f"Asking {model['name']}. Loading can take a while; Ctrl+C stops and keeps the text.\n")
    revision = records.code_revision()
    started = datetime.now(UTC)
    with single_interrupt():
        reply = ollama.chat(
            model["name"],
            case["prompt"],
            settings,
            on_text=lambda text: print(printable(text), end="", flush=True),
        )
        record = records.new_record(case, model, settings, reply, started, revision)
        path = records.save_new(record, started, records.RUNS)
    print(f"\n\n{report(record)}\nSaved:        {path}")
    return 0 if records.is_complete(record) else 1


def ask_label(item: dict[str, str], current: str) -> str:
    print(f"\n{printable(item['id'])}: {printable(item['criterion'])}")
    question = f"c = covered, m = missing, u = unreviewed, Enter = keep ({current}): "
    while True:
        choice = input(question).strip().lower()
        if not choice:
            return current
        if choice in ANSWERS:
            return ANSWERS[choice]


def assess(arguments: argparse.Namespace) -> int:
    path = arguments.file or records.latest(records.RUNS)
    record = records.load(path)
    if not records.is_complete(record):
        print(f"{report(record)}\nOnly a complete answer can be assessed.")
        return 1
    print(f"{printable(record['reply']['text'])}\n\nRun: {path}")
    print(f"\nCounting rule: {printable(record['case']['counting_rule'])}")
    old = record["assessment"]
    labels = {
        item["id"]: ask_label(item, old["labels"][item["id"]])
        for item in record["case"]["reference"]
    }
    print("\nWrong statements or sources you noticed are kept as a note and do not change recall.")
    note = input("Note (Enter = keep the current one): ").strip() or old["note"]
    record = records.assessed(record, labels, note)
    records.update(path, record)
    print(f"\n{report(record)}\nSaved:        {path}")
    return 0


def show(arguments: argparse.Namespace) -> int:
    path = arguments.file or records.latest(records.RUNS)
    record = records.load(path)
    print(f"{printable(record['reply']['text'])}\n\n{report(record)}")
    if record["assessment"]["note"]:
        print(f"Note:         {printable(record['assessment']['note'])}")
    print(f"File:         {path}")
    return 0


def parser() -> argparse.ArgumentParser:
    defaults = ollama.Settings()
    result = argparse.ArgumentParser(prog="python -m evaluation", description=__doc__)
    commands = result.add_subparsers(required=True)
    command = commands.add_parser("run", help="ask the local model and store the answer")
    command.add_argument("--model", default="qwen2.5:3b")
    command.add_argument("--case", type=Path, default=records.DEFAULT_CASE)
    command.add_argument("--temperature", type=float, default=defaults.temperature)
    command.add_argument("--seed", type=int, default=defaults.seed)
    command.add_argument("--num-ctx", type=int, default=defaults.num_ctx)
    command.add_argument("--num-predict", type=int, default=defaults.num_predict)
    command.set_defaults(function=run)
    for name, function, text in (
        ("assess", assess, "assess the reference items of a run by hand"),
        ("show", show, "show a run"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("file", type=Path, nargs="?", help="default: the latest run")
        command.set_defaults(function=function)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        return int(arguments.function(arguments))
    except (ollama.OllamaError, OSError, ValueError) as error:
        print(f"Error: {printable(str(error))}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped, nothing was saved.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
