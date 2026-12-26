#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON:-python}"
MODE="${1:-}"
if [[ "$MODE" != "" && "$MODE" != "--coverage" ]]; then
  printf "Uso: %s [--coverage]\n" "$0" >&2
  exit 2
fi

printf '\n== Ambiente ==\n'
"$PYTHON_BIN" --version
"$PYTHON_BIN" -m pytest --version

printf '\n== Compilacao ==\n'
"$PYTHON_BIN" -m compileall -q \
  core config markets simulation tests \
  investai_core investai_data investai_quant investai_risk investai_brain \
  investai_orchestrator investai_observability tests_integration

printf '\n== Suite completa ==\n'
if [[ "${1:-}" == "--coverage" ]]; then
  "$PYTHON_BIN" -m pytest -q -W always::ResourceWarning --cov --cov-report=term-missing
else
  "$PYTHON_BIN" -m pytest -q -W always::ResourceWarning
fi

printf '\nQualidade concluida. Isso nao substitui validacao operacional no Termux.\n'
