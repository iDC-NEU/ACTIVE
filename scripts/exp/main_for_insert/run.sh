#!/usr/bin/env bash
mode=insert
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
root="$(cd -- "$here/../../.." && pwd -P)"
DATASET_DIR="${DATASET_DIR:-$root/datasets/OpenImage}"
PREPARED_DIR="${PREPARED_DIR:-}"
UPDATE_METHOD=active
MODALITY1="${MODALITY1:-img}"
MODALITY2="${MODALITY2:-text}"
EF_BUILD=200 EF_UPDATE=100 R=40 THREADS=32 ROUNDS=10 ANGLE=10 L=100 K=10
DRY_RUN=0
prepare_hint() {
    echo "Provide the four selected base and query vectors and prepare a fresh output directory with" >&2
    printf 'python3 %q %q --modality1 %q --modality2 %q --long-term-rounds 0\n' "$root/scripts/data_tools/prepare.py" "$DATASET_DIR" "$MODALITY1" "$MODALITY2" >&2
}
source "$here/../../operations/common.sh" "$@"
[[ "$UPDATE_METHOD" == active ]] || fail "The initial index must use ACTIVE"

methods=(deg active)
binary=insert
flag=0
graph="$INSERT_INDEX"
base=("$PREPARED_DIR/base_for_insert/base_${MODALITY1}_emb.fvecs" "$PREPARED_DIR/base_for_insert/base_${MODALITY2}_emb.fvecs")
options=()

# Check only the workload used by this experiment.
trap 'if (( $? != 0 )); then prepare_hint; fi' EXIT
validate_queries
require_files "${base[@]}" "$PREPARED_DIR/manifest.json"
collect_updates "$mode"
"$PYTHON" -B - "$mode" "$PREPARED_DIR" "$ROUNDS" "$K" "$MODALITY1" "$MODALITY2" <<'PY'
import json
from pathlib import Path
import sys

mode, directory, rounds, k, first, second = sys.argv[1:]
path = Path(directory)
data = json.loads((path / "manifest.json").read_text())
n = data["inputs"][f"base_{first}_emb.fvecs"]["count"]
if (data["modalities"] != [first, second] or data["rounds"] < int(rounds)
        or data["k"] < int(k) or float(data["update_rate"]) != 0.01
        or data["batch_size"] != int(n * 0.01) or mode not in data["experiments"]
        or (data.get("base_for_insert_range") != [0, n // 2])):
    sys.exit("Expected ten 1% rounds with K >= 10 and a matching initial base")
PY
trap - EXIT

experiment_build_targets=(build_index "$binary")
require_binary "$binary"
if [[ ! -e "$graph" && ! -L "$graph" ]]; then
    require_binary build_index
    mkdir -p -- "$(dirname -- "$graph")"
    run_command "$BIN_DIR/build_index" "${base[@]}" "$graph" "$EF_BUILD" "$R" "$THREADS" 1 1 \
        --update-method active --angle "$ANGLE"
    index_state record "$graph" "${base[@]}"
fi
# The construction method stays ACTIVE even when the update strategy changes.
require_index "$graph"
for method in "${methods[@]}"; do
    echo "Running $mode with $method on $graph"
    (set -o noclobber
     run_command "$BIN_DIR/$binary" "$graph" "$BASE_IMG" "$BASE_TEXT" \
        "${trace_files[@]}" "${gt_files[@]}" "$EF_UPDATE" "$R" "$THREADS" "$flag" "$L" "$K" "$ANGLE" \
        "$ALPHA" "$QUERY_IMG" "$QUERY_TEXT" --update-method "$method" "${options[@]}" \
        >"$LOG_DIR/$method.log" 2>&1) || { tail -20 "$LOG_DIR/$method.log" >&2; exit 1; }
done
"$PYTHON" -B "$here/summarize.py" "$LOG_DIR"
