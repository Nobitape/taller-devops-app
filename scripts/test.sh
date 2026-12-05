#!/usr/bin/env bash
# Uso: scripts/test.sh <auth|web|all>
# Crea un venv local, ejecuta pytest y deja coverage.xml en la raiz del workspace.
set -euo pipefail

TARGET="${1:-all}"
cd "$(dirname "$0")/.."

python3 -m venv .venv
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q pytest pytest-cov pytest-mock requests_mock python-dotenv requests \
    fastapi uvicorn redis PyJWT flask httpx

case "$TARGET" in
  auth) PATHS="tests/src/auth"; COV="--cov=." ;;
  web)  PATHS="tests/src/web";  COV="--cov=." ;;
  all)  PATHS="tests";          COV="--cov=." ;;
  *) echo "Objetivo invalido: $TARGET" >&2; exit 2 ;;
esac

python -m compileall -q src
python -m pytest $PATHS $COV --cov-report=xml:coverage.xml --cov-report=term -q
