#!/bin/bash
# Start the shared engine gateway.  Requires ENGINES_ROOT (shuntian/engines).
set -euo pipefail
: "${ENGINES_ROOT:?set ENGINES_ROOT to the shuntian/engines directory}"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$ENGINES_ROOT/bazi_paipan/.venv/bin/python"
export PYTHONPATH="$ENGINES_ROOT/time_engine/src:$ENGINES_ROOT/bazi_paipan/src:$ENGINES_ROOT/ziwei/src:$ENGINES_ROOT/heluo/src:$ENGINES_ROOT/luming/src:$ENGINES_ROOT/mangpai/src:$REPO_ROOT/engine-gateway/src"
exec "$PY" -m engine_gateway.server --host "${GATEWAY_HOST:-127.0.0.1}" --port "${GATEWAY_PORT:-8710}"
