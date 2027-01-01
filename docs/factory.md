# Shared building blocks

halokline uses the shared building blocks of the Attention Matters software factory (private repository attentionmatters-dev/Attention-Matters, ADR-0001). Set up from the project template on 2026-12-26. This list records each building block and whether it still matches the factory. Check it before changing a building block listed here, and update it in the same pull request.

**Status:** *same* (identical to the factory), *adapted* (same principle, project-specific content), *diverging* (deliberately different), *pending* (not built yet).

| Building block | Files | Status | Reason for deviation |
| --- | --- | --- | --- |
| Hard rules and working agreement | `CLAUDE.md`, `AGENTS.md` | adapted | All agents; mentoring, discussion and owner agreement before new work, explicit implementation authorization. |
| No tool attribution, commit identity | `CLAUDE.md`, `.claude/settings.json` | same | – |
| No open weaknesses in public places | `CLAUDE.md`, `SECURITY.md`, `tools/public_write_guard.py`, hook in `.claude/settings.json` | same | – |
| Workflow, Ready and Done | `CONTRIBUTING.md`, `.github/pull_request_template.md` | adapted | Outcome-based increments; owner agreement before issue creation and implementation authorization before Ready. Existing checks and owner merge retained. |
| Documentation standard | `docs/README.md` and folder structure | adapted | Research plan and learning method. |
| Threat model | `docs/architecture/threat-model.md` | adapted | Initial conceptual data flows; controls not verified. |
| Quality goals | `docs/development/quality.md` | adapted | Initial goals; measurable experiment thresholds before runs. |
| Single check entry point | `tools/check.sh` | same | – |
| Quality gate, commit hygiene, pull request title check | `tools/gate.sh`, `.github/workflows/ci.yml` (version), `tools/*-exceptions.txt`, `pyproject.toml` | same | Shared repository [quality-gate](https://github.com/attentionmatters-dev/quality-gate). |
| Security analysis | `.github/workflows/codeql.yml` | same | Public repositories only. |
| Public security rating | `.github/workflows/scorecard.yml`, badge in `README.md` | same | OpenSSF Scorecard, weekly; public repositories only. |
| Removal of tool attribution | `tools/strip_attribution.py`, `.github/workflows/strip-attribution.yml` | same | – |
| Secret scan | `.github/workflows/ci.yml`, job *Secret scan* | same | – |
| Keys and tokens: avoid, cut, date, list | `CLAUDE.md` | adapted | Retained key rules; explicit budget approval. |
| Dependency updates | `.github/dependabot.yml` | same | GitHub Actions only until the project has dependencies. |
| Branch protection | `.github/rulesets/protect-main.json` | same | Applied by the owner in the repository settings; the CodeQL rule is there a ruleset of its own, *codeql-main*. |
| Platform contract | fruehlux `docs/platform-contract.md` | pending | Only if the project runs on fruehlux. |
| Evaluation as a gate | `docs/research/plan.md` | pending | Protocol and first manual evaluation of one case exist (`docs/research/evaluation.md`); no automatic gate. |
| Private vulnerability reporting | `SECURITY.md` | pending | Owner enables in repository settings. |
| Learning and evidence | `docs/development/learning-method.md` | adapted | Equal product and competence outcomes; orientation, integration, application and reflection; evidence at meaningful increments, not every PR. Return findings to Attention Matters. |

`public_write_guard.py` and `strip_attribution.py` have their reference implementation and tests in fruehlux, the quality gate in [quality-gate](https://github.com/attentionmatters-dev/quality-gate).
