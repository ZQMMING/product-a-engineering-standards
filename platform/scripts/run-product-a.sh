#!/bin/bash
# Start Product A backend + static frontend.  Assumes the gateway is running.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PRODUCT_A_PYTHON:-python3}"
export ENGINE_GATEWAY_URL="${ENGINE_GATEWAY_URL:-http://127.0.0.1:8710}"
export PRODUCT_A_PORT="${PRODUCT_A_PORT:-8711}"
export PRODUCT_A_HOST="${PRODUCT_A_HOST:-127.0.0.1}"
export PRODUCT_A_WEB_ROOT="$REPO_ROOT/products/product-a-web"
exec "$PY" "$REPO_ROOT/products/product-a-web/server/a_backend.py"
