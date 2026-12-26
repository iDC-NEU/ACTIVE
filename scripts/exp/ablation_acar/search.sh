#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/common.sh"
check_search_data
for variant in nofl active; do
    index_state check "$variant"
done
mkdir -p "$LOG_DIR"
compile_targets search
for variant in nofl active; do
    echo "Searching $variant"
    FULL_INDEX="$here/$variant.index" ACTIVE_LOGGED_ENTRY=search \
        bash "$ops/search.sh" "$DATASET_DIR" 2>&1 | tee "$LOG_DIR/search_$variant.log"
done
python3 -B "$here/summarize.py" "$LOG_DIR"
echo "Logs in $LOG_DIR"
