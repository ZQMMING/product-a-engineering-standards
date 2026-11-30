#!/bin/bash
# Gateway unit tests on the engines venv.
set -euo pipefail
: "${ENGINES_ROOT:?set ENGINES_ROOT}"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$ENGINES_ROOT/bazi_paipan/.venv/bin/python"
export PYTHONPATH="$ENGINES_ROOT/time_engine/src:$ENGINES_ROOT/bazi_paipan/src:$ENGINES_ROOT/ziwei/src:$ENGINES_ROOT/heluo/src:$ENGINES_ROOT/luming/src:$ENGINES_ROOT/mangpai/src:$REPO_ROOT/engine-gateway/src"
cd "$REPO_ROOT/engine-gateway"
exec "$PY" -m unittest discover -s tests -v
