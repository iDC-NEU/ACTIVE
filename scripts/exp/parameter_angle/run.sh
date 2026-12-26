#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATASET_DIR="${DATASET_DIR:-${ACTIVE_ROOT:-$HERE/../../..}/datasets/OpenImage}"
ROUNDS=5
UPDATE_METHOD=active
ANGLE=10
CL_1=0.3333333333333333
CL_2=0.5
experiment_build_targets=(build_index update insert)
source "$HERE/../../operations/common.sh" "$@"

[[ "$UPDATE_METHOD" == active ]] || fail 'The angle sweep requires the ACTIVE update method'
export INDEX_BUILD_ANGLE=10
read -r -a angles <<< "${ANGLE_VALUES:-10 30 50 70 90}"
(( ${#angles[@]} > 0 )) || fail 'Specify at least one update angle'
declare -A seen=()
for angle in "${angles[@]}"; do
    case "$angle" in
        10|30|50|70|90) ;;
        *) fail "Expected update angles from 10, 30, 50, 70 and 90: $angle" ;;
    esac
    [[ -z "${seen[$angle]:-}" ]] || fail "Duplicate update angle: $angle"
    seen[$angle]=1
done
require_files "$BASE_IMG" "$BASE_TEXT" "$QUERY_IMG" "$QUERY_TEXT"

SEED="${SEED:-42}"
ALPHA_MIN="${ALPHA_MIN:-0}"
ALPHA_MAX="${ALPHA_MAX:-1}"
check_preparation() {
    "$PYTHON" -B "$HERE/check_inputs.py" "$DATASET_DIR" "$PREPARED_DIR" \
        "$MODALITY1" "$MODALITY2" "$ROUNDS" "$K" "$SEED" "$ALPHA_MIN" "$ALPHA_MAX"
}
if [[ ! -d "$PREPARED_DIR" ]] || ! check_preparation; then
    if [[ -e "$PREPARED_DIR" || -L "$PREPARED_DIR" ]]; then
        PREPARED_DIR="${PREPARED_DIR}.parameter-angle"
    fi
    if [[ ! -d "$PREPARED_DIR" ]] || ! check_preparation; then
        [[ ! -e "$PREPARED_DIR" && ! -L "$PREPARED_DIR" ]] ||
            fail "Choose a fresh PREPARED_DIR. Existing inputs were preserved: $PREPARED_DIR"
        run_command "$PYTHON" -B "$RUN_SCRIPT_DIR/../data_tools/prepare.py" "$DATASET_DIR" \
            --output "$PREPARED_DIR" --modality1 "$MODALITY1" --modality2 "$MODALITY2" \
            --k "$K" --threads "$THREADS" --rounds "$ROUNDS" --long-term-rounds 0 \
            --update-rate 0.01 --seed "$SEED" --alpha-min "$ALPHA_MIN" --alpha-max "$ALPHA_MAX"
        if [[ "$DRY_RUN" == 0 ]]; then check_preparation; fi
    fi
fi

require_binary update
require_binary insert
AUTO_BUILD=0 LOG_DIR="$LOG_DIR/index" run_command \
    bash "$RUN_SCRIPT_DIR/build.sh" "$DATASET_DIR" --update-method active --angle "$INDEX_BUILD_ANGLE"
for angle in "${angles[@]}"; do
    printf 'Update angle %s, index angle %s\n' "$angle" "$INDEX_BUILD_ANGLE"
    LOG_DIR="$LOG_DIR/angle_$angle" AUTO_BUILD=0 EF_UPDATE=100 run_command \
        bash "$RUN_SCRIPT_DIR/delete.sh" "$DATASET_DIR" --update-method active --angle "$angle" \
        --cl-1 0.3333333333333333 --cl-2 0.5
    LOG_DIR="$LOG_DIR/angle_$angle" AUTO_BUILD=0 EF_UPDATE=200 run_command \
        bash "$RUN_SCRIPT_DIR/insert.sh" "$DATASET_DIR" --update-method active --angle "$angle"
done
run_command "$PYTHON" -B "$HERE/summarize.py" "$LOG_DIR" --angles "${angles[@]}"
