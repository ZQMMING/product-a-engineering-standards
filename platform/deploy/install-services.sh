#!/bin/bash
# 安装/更新 systemd 单元：shuntian-gateway（仅 127.0.0.1:8710）+ shuntian-product-a（0.0.0.0:8711）
# 路径自动按当前仓库位置生成，可用 GATEWAY_PORT / PRODUCT_A_PORT / PRODUCT_A_HOST 覆盖。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ENGINES_ROOT="${ENGINES_ROOT:-$(cd "$REPO_ROOT/../engines" && pwd)}"
GATEWAY_PORT="${GATEWAY_PORT:-8710}"
PRODUCT_A_PORT="${PRODUCT_A_PORT:-8711}"
PRODUCT_A_HOST="${PRODUCT_A_HOST:-0.0.0.0}"
RUN_USER="${RUN_USER:-$(id -un)}"
RUN_GROUP="${RUN_GROUP:-$(id -gn)}"
UNIT_DIR="${UNIT_DIR:-/etc/systemd/system}"

if [ ! -x "$ENGINES_ROOT/.venv/bin/python" ] && [ ! -x "$ENGINES_ROOT/bazi_paipan/.venv/bin/python" ]; then
  echo "运行时未就绪：先执行 platform/deploy/bootstrap-runtime.sh" >&2
  exit 1
fi

sudo tee "$UNIT_DIR/shuntian-gateway.service" >/dev/null <<EOF
[Unit]
Description=Shuntian shared engine gateway (loopback ${GATEWAY_PORT})
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${RUN_USER}
Group=${RUN_GROUP}
WorkingDirectory=${REPO_ROOT}
Environment=ENGINES_ROOT=${ENGINES_ROOT}
Environment=GATEWAY_HOST=127.0.0.1
Environment=GATEWAY_PORT=${GATEWAY_PORT}
Environment=PYTHONUNBUFFERED=1
ExecStart=/bin/bash ${REPO_ROOT}/platform/scripts/run-gateway.sh
Restart=always
RestartSec=2
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
EOF

sudo tee "$UNIT_DIR/shuntian-product-a.service" >/dev/null <<EOF
[Unit]
Description=Shuntian Product A (website + API, ${PRODUCT_A_HOST}:${PRODUCT_A_PORT})
After=network-online.target shuntian-gateway.service
Wants=network-online.target
Requires=shuntian-gateway.service

[Service]
Type=simple
User=${RUN_USER}
Group=${RUN_GROUP}
WorkingDirectory=${REPO_ROOT}
Environment=ENGINE_GATEWAY_URL=http://127.0.0.1:${GATEWAY_PORT}
Environment=PRODUCT_A_HOST=${PRODUCT_A_HOST}
Environment=PRODUCT_A_PORT=${PRODUCT_A_PORT}
Environment=PYTHONUNBUFFERED=1
ExecStart=/bin/bash ${REPO_ROOT}/platform/scripts/run-product-a.sh
Restart=always
RestartSec=2
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now shuntian-gateway.service shuntian-product-a.service

echo "== 状态"
systemctl --no-pager --lines=0 status shuntian-gateway.service | head -3
systemctl --no-pager --lines=0 status shuntian-product-a.service | head -3
echo "== 探活"
sleep 2
curl -s -m 5 "http://127.0.0.1:${GATEWAY_PORT}/healthz"; echo
curl -s -o /dev/null -w "product-a index: %{http_code}\n" -m 5 "http://127.0.0.1:${PRODUCT_A_PORT}/"