#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATASET_DIR="${DATASET_DIR:-${ACTIVE_ROOT:-$HERE/../../..}/datasets/OpenImage}"
ROUNDS=10
UPDATE_METHOD=active
experiment_build_targets=(build_index update)
source "$HERE/../../operations/common.sh" "$@"

[[ "$UPDATE_METHOD" == active ]] || fail 'The CL sweep requires the ACTIVE update method'
require_files "$BASE_IMG" "$BASE_TEXT" "$QUERY_IMG" "$QUERY_TEXT"
[[ "$FULL_INDEX" != "$INSERT_INDEX" ]] || fail 'Use a full-base index for the CL sweep'
SEED="${SEED:-42}"
ALPHA_MIN="${ALPHA_MIN:-0}"
ALPHA_MAX="${ALPHA_MAX:-1}"

check_preparation() {
    "$PYTHON" -B "$HERE/check_inputs.py" "$DATASET_DIR" "$PREPARED_DIR" \
        "$MODALITY1" "$MODALITY2" "$ROUNDS" "$K" "$SEED" "$ALPHA_MIN" "$ALPHA_MAX"
}
if [[ ! -d "$PREPARED_DIR" ]] || ! check_preparation; then
    if [[ -e "$PREPARED_DIR" || -L "$PREPARED_DIR" ]]; then
        PREPARED_DIR="${PREPARED_DIR}.parameter-cl"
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

if [[ -e "$FULL_INDEX" || -L "$FULL_INDEX" ]]; then
    index_state check "$FULL_INDEX" "$BASE_IMG" "$BASE_TEXT"
else
    require_binary build_index
    if [[ "$DRY_RUN" == 0 ]]; then
        mkdir -p -- "$(dirname -- "$FULL_INDEX")"
        index_stage="$(mktemp -d -- "$(dirname -- "$FULL_INDEX")/.build-cl-index.XXXXXXXX")"
        trap 'rm -f -- "$index_stage/full.index"; rmdir -- "$index_stage"' EXIT
        run_command "$BIN_DIR/build_index" "$BASE_IMG" "$BASE_TEXT" "$index_stage/full.index" \
            "$EF_BUILD" "$R" "$THREADS" 1 1 --update-method active --angle "$ANGLE"
        ln -T -- "$index_stage/full.index" "$FULL_INDEX"
        index_state record "$FULL_INDEX" "$BASE_IMG" "$BASE_TEXT"
    else
        run_command "$BIN_DIR/build_index" "$BASE_IMG" "$BASE_TEXT" "$FULL_INDEX" \
            "$EF_BUILD" "$R" "$THREADS" 1 1 --update-method active --angle "$ANGLE"
    fi
fi
require_binary update

grid="$("$PYTHON" -B "$HERE/summarize.py" --grid)"
printf 'Shared ACTIVE full index %s\n' "$FULL_INDEX"
while read -r label cl1_label cl2_label cl1 cl2; do
    printf 'CL_1=%s CL_2=%s\n' "$cl1_label" "$cl2_label"
    LOG_DIR="$LOG_DIR/$label" AUTO_BUILD=0 run_command \
        bash "$RUN_SCRIPT_DIR/delete.sh" "$DATASET_DIR" \
        --update-method active --cl-1 "$cl1" --cl-2 "$cl2" </dev/null
done <<< "$grid"

run_command "$PYTHON" -B "$HERE/summarize.py" "$LOG_DIR"
