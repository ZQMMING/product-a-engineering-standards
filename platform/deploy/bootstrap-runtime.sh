#!/bin/bash
# 建立/重建 Ubuntu 运行时：engines/.venv 统一装七包，各包 .venv 指向同一环境。
# 幂等：可反复执行。用于换机、迁移后重建（.venv 不入备份、不入 git）。
set -euo pipefail

: "${ENGINES_ROOT:?用法: ENGINES_ROOT=<shuntian/engines> bash bootstrap-runtime.sh}"

PY_VER="${PY_VER:-3.12}"
UV="${UV:-$HOME/.local/bin/uv}"

if [ ! -x "$UV" ]; then
  echo "找不到 uv：$UV" >&2
  echo "安装：curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 1
fi

cd "$ENGINES_ROOT"

echo "== 1/3 创建 engines/.venv (python $PY_VER)"
rm -rf .venv
"$UV" venv --python "$PY_VER" .venv

echo "== 2/3 安装七包 + 测试依赖"
"$UV" pip install --python .venv/bin/python \
  -e ./time_engine -e ./bazi_paipan -e ./ziwei -e ./heluo \
  -e ./luming -e ./mangpai -e ./huangli \
  timezonefinder pytest pytest-timeout

echo "== 3/3 各包 .venv 指向统一环境"
for p in time_engine bazi_paipan ziwei heluo luming mangpai huangli; do
  if [ -d "$p" ]; then
    rm -rf "$p/.venv"
    ln -sfn ../.venv "$p/.venv"
  fi
done

echo "== 自检"
.venv/bin/python - <<'PY'
import time_engine, bazi_paipan, ziwei, heluo, luming, mangpai, huangli
print("imports ok:", time_engine.__name__, bazi_paipan.__name__, ziwei.__name__,
      heluo.__name__, luming.__name__, mangpai.__name__, huangli.__name__)
PY
echo "运行时就绪：$ENGINES_ROOT/.venv"