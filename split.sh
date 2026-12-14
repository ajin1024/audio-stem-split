#!/usr/bin/env bash
# No installs, no profile changes; launch the prepared Python interpreter with bytecode disabled.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${SPLIT_PYTHON:-}" && -x "${SPLIT_PYTHON}" ]]; then
  PYTHON_BIN="${SPLIT_PYTHON}"
elif [[ -x "${SCRIPT_DIR}/.venv/bin/python" ]]; then
  PYTHON_BIN="${SCRIPT_DIR}/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "Prepared Python interpreter not found. Create .venv in ${SCRIPT_DIR} or set SPLIT_PYTHON." >&2
  exit 1
fi

export PYTHONUTF8=1
exec "${PYTHON_BIN}" -B -X utf8 "${SCRIPT_DIR}/split.py" "$@"
