#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PYTHON_BIN="${PYTHON:-python}"

printf '\n== Ambiente local (Termux quando PREFIX estiver definido) ==\n'
"$PYTHON_BIN" - <<'PY'
import platform
import sqlite3
import sys
print("Python:", sys.version.replace("\n", " "))
print("SQLite:", sqlite3.sqlite_version)
print("Platform:", platform.platform())
print("Machine:", platform.machine())
print("Termux PREFIX:", __import__("os").environ.get("PREFIX", "nao detectado"))
PY

printf '\n== Testes + compilacao ==\n'
bash "$ROOT/scripts/run_quality.sh"

printf '\nVALIDACAO LOCAL CONCLUIDA. Registre a saida e nao habilite execucao real.\n'
