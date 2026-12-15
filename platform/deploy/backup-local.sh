#!/bin/bash
# 本地增量备份：硬链接快照，只备份源码与文档，排除可重建的运行时产物。
# 用法：SRC=... DST=... KEEP=7 bash backup-local.sh
set -euo pipefail

SRC="${SRC:-$(cd "$(dirname "$0")/../../.." && pwd)}"
DST="${DST:-/run/media/wisdom/500G/backups/auto}"
KEEP="${KEEP:-7}"
TS="$(date +%Y%m%d-%H%M)"
CUR="$DST/$TS"

if [ ! -d "$(dirname "$DST")" ]; then
  echo "备份盘未挂载：$(dirname "$DST")" >&2
  exit 1
fi
mkdir -p "$DST"

LINK=()
[ -L "$DST/latest" ] && LINK=(--link-dest="$(readlink -f "$DST/latest")")

rsync -aHAX --numeric-ids ${LINK[@]+"${LINK[@]}"} \
  --exclude '.venv/' --exclude 'node_modules/' --exclude '__pycache__/' \
  --exclude '.pytest_cache/' --exclude '*.pyc' \
  "$SRC/" "$CUR/"

ln -sfn "$CUR" "$DST/.latest.new"
mv -Tf "$DST/.latest.new" "$DST/latest"

# 只保留最近 KEEP 份
ls -1dt "$DST"/20* 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
  rm -rf "$old"
done

echo "snapshot: $CUR"
du -sh "$CUR" 2>/dev/null | awk '{print "size: "$1}'
echo "kept: $(ls -1d "$DST"/20* 2>/dev/null | wc -l) snapshots"