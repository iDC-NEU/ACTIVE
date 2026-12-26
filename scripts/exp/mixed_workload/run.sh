#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATASET_DIR="${DATASET_DIR:-${ACTIVE_ROOT:-$HERE/../../..}/datasets/OpenImage}"
ROUNDS="${MIXED_ROUNDS:-${ROUNDS:-10}}"
EF_UPDATE="${EF_UPDATE:-200}"
export MIXED_REQUESTED_METHOD="${MIXED_REQUESTED_METHOD-${UPDATE_METHOD:-}}"
initial_index_method=active
experiment_build_targets=(build_index mixed_workload_timeline)
source "$HERE/../../operations/common.sh" "$@"

[[ "${INDEX_BUILD_METHOD:-active}" == active ]] || fail 'Concurrent read-write updates require an ACTIVE initial index'
(( THREADS >= 2 )) || fail 'Concurrent read-write updates require at least two threads'
if [[ "$update_method_arg_seen" == 1 ]]; then
    methods=("$UPDATE_METHOD")
elif [[ -n "$MIXED_REQUESTED_METHOD" ]]; then
    methods=("$MIXED_REQUESTED_METHOD")
else
    methods=(active deg deg_freshdiskann)
fi
require_files "$BASE_IMG" "$BASE_TEXT" "$QUERY_IMG" "$QUERY_TEXT"
for method in "${methods[@]}"; do
    if [[ "$DRY_RUN" == 0 && ( -e "$LOG_DIR/$method/mixed_workload.log" || -e "$LOG_DIR/$method/query_timeline.csv" ) ]]; then
        fail "Results already exist in $LOG_DIR/$method"
    fi
done

source "$HERE/../long_term_update/sliding_inputs.sh"
require_binary mixed_workload_timeline
for method in "${methods[@]}"; do
    method_log="$LOG_DIR/$method"
    csv="$method_log/query_timeline.csv"
    cmd=("$BIN_DIR/mixed_workload_timeline" "$graph" "$BASE_IMG" "$BASE_TEXT"
         "$alpha" "$QUERY_IMG" "$QUERY_TEXT" "$csv"
         "$EF_UPDATE" "$R" "$THREADS" "$method" "$L" "$K" "$ANGLE"
         "${QUERY_SEED:-20260725}" "${QUERY_DELAY_MS:-1}" "$CL_1" "$CL_2"
         --traces "${trace_files[@]}")
    if [[ "$DRY_RUN" == 1 ]]; then
        run_command "${cmd[@]}"
        continue
    fi
    mkdir -p -- "$method_log"
    raw="$method_log/mixed_workload.log"
    printf 'Concurrent read-write updates, method %s, initial index %s, rounds %s\n' \
        "$method" "$graph" "$ROUNDS"
    if ! (set -o noclobber; run_command "${cmd[@]}" >"$raw" 2>&1); then
        tail -n 15 "$raw" >&2
        fail "Concurrent read-write updates failed. See $raw"
    fi
    printf 'Query latency CSV %s\n' "$csv"
done
