#!/usr/bin/env bash
set -euo pipefail

# Dev bootstrap script: create venv, install editable package, install playwright browsers.
# Idempotent: reuses existing venv if present.

PYTHON=${PYTHON:-python}
VENV_DIR=.venv

if [ ! -d "$VENV_DIR" ]; then
  echo "[bootstrap] Creating venv"
  $PYTHON -m venv $VENV_DIR
fi

# shellcheck disable=SC1091
source $VENV_DIR/Scripts/activate 2>/dev/null || source $VENV_DIR/bin/activate

echo "[bootstrap] Python: $(which python)"

echo "[bootstrap] Editable install"
pip install -e .

echo "[bootstrap] Install playwright browsers (chromium)"
python -m playwright install chromium

echo "[bootstrap] Done. Activate later with: source $VENV_DIR/Scripts/activate"
