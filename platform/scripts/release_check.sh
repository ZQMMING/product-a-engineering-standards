#!/usr/bin/env bash
# 最小发布检查单（手动一键跑）。不接外部 CI。
# 用法：ENGINES_ROOT=/path/to/shuntian/engines bash platform/scripts/release_check.sh
set -uo pipefail

: "${ENGINES_ROOT:?set ENGINES_ROOT to the shuntian/engines directory}"
ENGINE_ROOT="${ENGINE_ROOT:-$(dirname "$ENGINES_ROOT")/engine}"
ZIPING_ROOT="${ZIPING_ROOT:-$(dirname "$ENGINES_ROOT")/ziping}"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

fail=0
run() {
  local name="$1"; shift
  echo "===== $name ====="
  if "$@"; then echo "  OK: $name"; else echo "  FAIL: $name"; fail=1; fi
}

# 1. 七包
run "engines/verify_all" bash "$ENGINES_ROOT/scripts/verify_all.sh"

# 2. 母仓引擎域
run "engine/verify_engines" bash "$ENGINE_ROOT/scripts/verify_engines.sh"

# 3. ziping pytest + final_gate
ZIPING_PY="${ZIPING_PY:-$ZIPING_ROOT/.venv/bin/python}"
[[ -x "$ZIPING_PY" ]] || ZIPING_PY=python3
run "ziping/pytest" bash -c "cd '$ZIPING_ROOT' && '$ZIPING_PY' -m pytest -q"
run "ziping/final_gate" bash -c "cd '$ZIPING_ROOT' && '$ZIPING_PY' tests/final_gate.py"

# 4. gateway tests
run "gateway/tests" bash "$REPO_ROOT/platform/scripts/test-gateway.sh"

# 5. product-a static validation
run "product-a/static" bash -c "cd '$REPO_ROOT/products/product-a-web' && node --check app.js && node --check live.js && node tests/validate.js"

echo "===== SUMMARY ====="
if [[ $fail -eq 0 ]]; then echo "ALL CHECKS PASSED"; else echo "SOME CHECKS FAILED"; fi
exit $fail
