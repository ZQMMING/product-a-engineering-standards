#!/bin/bash
# 一眼看本地状态：服务、端口、探活、最近备份、磁盘。
set -uo pipefail

echo "== 服务"
for u in shuntian-gateway shuntian-product-a shuntian-backup.timer; do
  printf '%-24s %-9s %s\n' "$u" "$(systemctl is-enabled "$u" 2>/dev/null)" "$(systemctl is-active "$u" 2>/dev/null)"
done

echo "== 端口"
ss -ltn | awk 'NR==1 || /:871[0-9]/'

echo "== 探活"
printf 'gateway  '; curl -s -m 4 http://127.0.0.1:8710/healthz || echo "down"; echo
printf 'product-a '; curl -s -o /dev/null -w '%{http_code}\n' -m 4 http://127.0.0.1:8711/

echo "== 运行时"
V="$HOME/项目/shuntian/engines/.venv/bin/python"
[ -x "$V" ] && echo "venv ok: $("$V" -V 2>&1)" || echo "venv MISSING（跑 platform/deploy/bootstrap-runtime.sh）"

echo "== 备份"
systemctl list-timers shuntian-backup.timer --no-pager 2>/dev/null | sed -n '2p'
ls -1dt /run/media/wisdom/500G/backups/auto/20* 2>/dev/null | head -3

echo "== 磁盘"
df -h / /run/media/wisdom/500G 2>/dev/null | awk 'NR==1 || /nvme0n1p2|sdc1/'