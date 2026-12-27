#!/usr/bin/env bash
# Runs the same checks locally and in CI: the tests of this project, then the
# shared quality gate (tools/gate.sh). Secret scanning (gitleaks) and CodeQL run
# in CI only.
#
# Usage: tools/check.sh [revision-range]
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -d tests ]; then
  echo "== Tests (pytest)"
  uv run --locked pytest -q --cov --cov-report=xml
fi

tools/gate.sh "$@"
