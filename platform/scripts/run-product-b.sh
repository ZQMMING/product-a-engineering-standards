#!/bin/bash
# Start the Product B skeleton (its own process and data directory).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
export ENGINE_GATEWAY_URL="${ENGINE_GATEWAY_URL:-http://127.0.0.1:8710}"
export PRODUCT_B_PORT="${PRODUCT_B_PORT:-8721}"
export PRODUCT_B_HOST="${PRODUCT_B_HOST:-127.0.0.1}"
export PRODUCT_B_DATA_DIR="${PRODUCT_B_DATA_DIR:-$HOME/.local/share/liorin-b}"
exec "${PRODUCT_B_PYTHON:-python3}" "$REPO_ROOT/products/product-b-app/backend/b_backend.py"
