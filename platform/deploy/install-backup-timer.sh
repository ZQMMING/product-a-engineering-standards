#!/bin/bash
# 安装每日本地备份定时器（systemd timer），03:30 跑一次，最多留 7 份硬链接快照。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DST="${BACKUP_DST:-/run/media/wisdom/500G/backups/auto}"
KEEP="${BACKUP_KEEP:-7}"
ON_CALENDAR="${BACKUP_ON_CALENDAR:-*-*-* 03:30:00}"
RUN_USER="${RUN_USER:-$(id -un)}"
UNIT_DIR="${UNIT_DIR:-/etc/systemd/system}"

sudo tee "$UNIT_DIR/shuntian-backup.service" >/dev/null <<EOF
[Unit]
Description=Shuntian local snapshot backup (hardlink, source only)
After=local-fs.target

[Service]
Type=oneshot
User=${RUN_USER}
WorkingDirectory=${REPO_ROOT}
Environment=SRC=${REPO_ROOT}/..
Environment=DST=${DST}
Environment=KEEP=${KEEP}
ExecStart=/bin/bash ${REPO_ROOT}/platform/deploy/backup-local.sh
Nice=10
IOSchedulingClass=idle
EOF

sudo tee "$UNIT_DIR/shuntian-backup.timer" >/dev/null <<EOF
[Unit]
Description=Daily Shuntian snapshot at ${ON_CALENDAR}

[Timer]
OnCalendar=${ON_CALENDAR}
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now shuntian-backup.timer
echo "== timer"
systemctl list-timers shuntian-backup.timer --no-pager | head -3
echo "== 立即跑一次做验证"
sudo systemctl start shuntian-backup.service
sleep 3
systemctl show -p Result -p ExecMainStatus shuntian-backup.service | tr '\n' ' '; echo
journalctl -u shuntian-backup.service -n 6 --no-pager | tail -6