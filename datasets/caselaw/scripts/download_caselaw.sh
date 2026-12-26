#!/usr/bin/env bash
set -euo pipefail

DOWNLOAD_DIR="${1:-$PWD/caselaw_multivector}"
BASE_URL="https://comp21storage.z5.web.core.windows.net/caselaw"

FILES=(
  caselaw_base_embeddings.bin
  caselaw_query_embeddings.bin
  caselaw_base_metadata.jsonl
  caselaw_query_metadata.jsonl
)

if [[ $# -gt 2 || ( $# -eq 2 && $2 != --with-official-gt ) ]]; then
  echo "Usage: $0 [download_dir] [--with-official-gt]" >&2
  exit 2
fi
if [[ ${2:-} == --with-official-gt ]]; then
  FILES+=(
    caselaw_gt_100.bin
    caselaw_gt_1M_100.bin
    caselaw_gt_100K_100.bin
    caselaw_query_filters.jsonl
    caselaw_filtered_gt.bin
    caselaw_filtered_gt_1M.bin
    caselaw_filtered_gt_100K.bin
  )
fi

command -v aria2c >/dev/null || {
  echo "aria2c is required" >&2
  exit 1
}

mkdir -p "$DOWNLOAD_DIR"

echo "下载目录：$DOWNLOAD_DIR"
df -h "$DOWNLOAD_DIR"

for file in "${FILES[@]}"; do
  echo
  echo "正在下载：$file"

  aria2c \
    --continue=true \
    --max-connection-per-server=8 \
    --split=8 \
    --min-split-size=16M \
    --max-tries=0 \
    --retry-wait=5 \
    --connect-timeout=30 \
    --timeout=60 \
    --lowest-speed-limit=100K \
    --file-allocation=none \
    --auto-file-renaming=false \
    --allow-overwrite=false \
    --console-log-level=notice \
    --summary-interval=10 \
    --dir="$DOWNLOAD_DIR" \
    --out="$file" \
    "$BASE_URL/$file"
done

echo
echo "下载完成"
du -sh "$DOWNLOAD_DIR"
ls -lh "$DOWNLOAD_DIR"
