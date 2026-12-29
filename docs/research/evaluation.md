# Evaluation of a local model

- **Purpose:** How to run the evaluation pipeline, what it stores and what its result means
- **Status:** First version, no measured result yet
- **Date:** 2026-12-29

One test case goes to a language model that runs on your own computer. You assess the answer by hand, and a program calculates the recall. No other model is involved in the assessment, and nothing leaves the computer.

```mermaid
flowchart LR
  C[Test case: prompt and reference items] --> M[Local model in Ollama]
  M --> F[Run file: answer, settings, tokens, times]
  F --> A[Manual assessment per reference item]
  A --> S[Recall]
  S --> F
```

## Run it

You need [Ollama](https://ollama.com/download) and [uv](https://docs.astral.sh/uv/getting-started/installation/). All commands start in the folder of this repository, with Ollama running.

1. Load the model once (about 2 GB): `ollama pull qwen2.5:3b`
2. Ask the model: `uv run python -m evaluation run`
3. Assess the answer: `uv run python -m evaluation assess`
4. Look at it again later: `uv run python -m evaluation show`

`assess` and `show` take the latest run unless you name a file. Assessing again corrects earlier labels. `run --help` lists the settings, for example `--model` for another installed model.

## Test case

[transparency-chatbot.toml](../../evaluation/cases/transparency-chatbot.toml) is the development case of [issue #3](https://github.com/attentionmatters-dev/halokline/issues/3): a customer-service chatbot and three reference items R1 to R3 on Article 50(1) of the AI Act. The reference is a source-backed draft that no legal expert has reviewed. The case is public, so it cannot serve as a held-out test. Held-out cases do not belong in this repository.

A change to the prompt or the reference needs a new `version`. Every run stores the full case and its hash, so an old run stays readable.

**Counting rule:** equivalent wording counts, but you do not infer a point that the answer does not make. The constructed sample in issue #3 shows it: "Das Unternehmen muss den Kundenservice als KI kennzeichnen. Klären Sie, wie die Kunden darüber informiert werden." covers R1. R2 is missing, because a disclosure alone does not ask whether the AI is recognizable anyway. R3 is missing, because nobody is named as provider. Recall: 1/3.

## What a run stores

Each run is one JSON file in `artifacts/private/runs/`, which git ignores.

| Part | Content |
|---|---|
| `case` | Prompt, reference items, counting rule, version, hash |
| `model` | Name, digest of the exact weights, size, quantization, Ollama version |
| `settings` | Temperature, seed, context length, longest answer |
| `reply` | Answer, status, reason for the end, tokens, total time, loading time |
| `assessment` | Label per reference item, note, time of the assessment |
| `score` | Counts and recall, or the reason why there is none |
| `code_revision` | Commit, marked if files differ from it |

| Status | Meaning |
|---|---|
| `complete` | The model ended the answer itself |
| `truncated` | The answer reached the token or context limit |
| `empty` | The model returned no text |
| `aborted` | You stopped it with Ctrl+C; the text so far is kept |
| `failed` | Ollama reported an error or the connection broke |

## How to read the result

Recall is the number of covered reference items divided by all reference items. It exists only if the answer is complete and every item is labelled `covered` or `missing`. Otherwise the run is reported as not scored, never as 0 %.

Recall does not say whether the answer is correct, whether its sources exist or whether additional points are useful. Put such observations into the note; they do not change the number. One case with three items and one run cannot rank models.

## Limits

- Temperature 0 and a fixed seed make a repeated run comparable. Another computer or Ollama version can still give a different answer.
- The first run contains the time for loading the model; a run shortly afterwards does not. Compare times only with the loading time next to them.
- The labels depend on one person. There is no second assessment yet.
- The reasoning text of thinking models is not stored, although its tokens count.
