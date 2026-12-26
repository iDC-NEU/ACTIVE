#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATASET_DIR="${DATASET_DIR:-${ACTIVE_ROOT:-$HERE/../../..}/datasets/OpenImage}"
ROUNDS="${LONG_TERM_ROUNDS:-${ROUNDS:-50}}"
EF_UPDATE="${EF_UPDATE:-200}"
# Preserve the caller's selection across common.sh's logging re-entry.
export SLIDING_REQUESTED_METHOD="${SLIDING_REQUESTED_METHOD-${UPDATE_METHOD:-}}"
initial_index_method=active
source "$HERE/../../operations/common.sh" "$@"

if [[ "${INDEX_BUILD_METHOD:-active}" != active ]]; then
    fail 'Long-term updates require an ACTIVE initial index'
fi
if [[ "$update_method_arg_seen" == 1 ]]; then
    methods=("$UPDATE_METHOD")
elif [[ -n "$SLIDING_REQUESTED_METHOD" ]]; then
    methods=("$SLIDING_REQUESTED_METHOD")
else
    methods=(active deg deg_freshdiskann)
fi
require_files "$BASE_IMG" "$BASE_TEXT" "$QUERY_IMG" "$QUERY_TEXT"
for input in "${methods[@]}"; do
    if [[ "$DRY_RUN" == 0 && -e "$LOG_DIR/$input/sliding.log" ]]; then
        fail "Log already exists: $LOG_DIR/$input/sliding.log"
    fi
done

source "$HERE/sliding_inputs.sh"
require_binary update

for method in "${methods[@]}"; do
    cmd=("$BIN_DIR/update" "$graph" "$BASE_IMG" "$BASE_TEXT"
         "${trace_files[@]}" "${gt_files[@]}"
         "$EF_UPDATE" "$R" "$THREADS" 2 "$L" "$K" "$ANGLE"
         "$alpha" "$QUERY_IMG" "$QUERY_TEXT" --update-method "$method"
         --cl-1 "$CL_1" --cl-2 "$CL_2")
    if [[ "$DRY_RUN" == 1 ]]; then
        run_command "${cmd[@]}"
        continue
    fi
    method_log="$LOG_DIR/$method"
    mkdir -p -- "$method_log"
    raw="$method_log/sliding.log"
    printf 'Update method %s, initial index %s, rounds %s, raw log %s\n' \
        "$method" "$graph" "$ROUNDS" "$raw"
    if ! (set -o noclobber; run_command "${cmd[@]}" >"$raw" 2>&1); then
        tail -n 15 "$raw" >&2
        fail "Sliding update failed. See $raw"
    fi
    "$PYTHON" -B "$HERE/summarize.py" "$raw" "$ROUNDS"
done
