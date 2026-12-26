#!/usr/bin/env bash
# Source after operations/common.sh to prepare and select a shared ACTIVE index.

collect_sliding_inputs() {
    alpha="${ALPHA_PATH:-$PREPARED_DIR/query_alpha.fvecs}"
    local sliding="${SLIDING_DIR:-$PREPARED_DIR/long_term}"
    local trace_dir="$sliding/traces" gt r tag
    if [[ -d "$sliding/trace" && ! -d "$trace_dir" ]]; then
        trace_dir="$sliding/trace"
    fi
    trace_files=()
    gt_files=()
    for ((r=0; r<=ROUNDS; ++r)); do
        printf -v tag '%02d' "$r"
        if ((r < ROUNDS)); then
            trace_files+=("$trace_dir/round_${tag}_trace.bin")
        fi
        gt="$sliding/gt/round_${tag}.ivecs"
        if [[ ! -f "$gt" && -d "$sliding/gt/round_${tag}" ]]; then
            gt="$sliding/gt/round_${tag}/top${K}_results.ivecs"
        fi
        gt_files+=("$gt")
    done
}

check_prepared_data() {
    local file
    for file in "$alpha" "${trace_files[@]}" "${gt_files[@]}"; do
        if [[ ! -s "$file" ]]; then
            printf 'Missing or empty file: %s\n' "$file" >&2
            return 1
        fi
    done
    local manifest_options=()
    if [[ -z "${SLIDING_DIR:-}" && -z "${ALPHA_PATH:-}" ]]; then
        manifest_options=(--manifest "$PREPARED_DIR/manifest.json")
    fi
    "$PYTHON" -B "$RUN_SCRIPT_DIR/../exp/long_term_update/check_inputs.py" "${manifest_options[@]}" "$ROUNDS" "$K" \
        "$BASE_IMG" "$BASE_TEXT" "$QUERY_IMG" "$QUERY_TEXT" "$alpha" \
        "${trace_files[@]}" "${gt_files[@]}"
}

check_half_base() {
    local kind name first second
    for kind in "$MODALITY1" "$MODALITY2"; do
        name="base_${kind}_emb.fvecs"
        first="$PREPARED_DIR/base_for_insert/$name"
        second="$PREPARED_DIR/base_for_long_term/$name"
        if [[ ! -s "$first" ]] || ! cmp -s "$first" "$second"; then
            printf 'Missing or mismatched initial base files for %s\n' "$name" >&2
            return 1
        fi
    done
}

collect_sliding_inputs
if ! check_prepared_data || {
    [[ -z "${INDEX_PATH:-}" || -z "${SLIDING_DIR:-}" ]] && ! check_half_base
}; then
    if [[ -n "${SLIDING_DIR:-}${ALPHA_PATH:-}" ]]; then
        fail 'Fix the supplied SLIDING_DIR or ALPHA_PATH, or unset them to generate inputs'
    fi
    if [[ -e "$PREPARED_DIR" || -L "$PREPARED_DIR" ]]; then
        PREPARED_DIR="${PREPARED_DIR}.long-term"
        collect_sliding_inputs
    fi
    if [[ ! -e "$PREPARED_DIR" ]] || ! check_prepared_data || ! check_half_base; then
        if [[ -e "$PREPARED_DIR" || -L "$PREPARED_DIR" ]]; then
            PREPARED_DIR="$LOG_DIR/prepared"
        fi
        preparation_rounds=$(( ROUNDS > 50 ? ROUNDS : 50 ))
        printf 'Prepare long-term data in %s\n' "$PREPARED_DIR"
        run_command "$PYTHON" -B "$RUN_SCRIPT_DIR/../data_tools/prepare.py" "$DATASET_DIR" \
            --output "$PREPARED_DIR" --modality1 "$MODALITY1" --modality2 "$MODALITY2" \
            --k "$K" --threads "$THREADS" --long-term-rounds "$preparation_rounds" \
            --update-rate "${UPDATE_RATE:-0.01}" --seed "${SEED:-42}" \
            --alpha-min "${ALPHA_MIN:-0}" --alpha-max "${ALPHA_MAX:-1}"
        collect_sliding_inputs
        if [[ "$DRY_RUN" == 0 ]]; then
            check_prepared_data
            check_half_base
        fi
    fi
fi
for file in "${trace_files[@]}" "${gt_files[@]}"; do
    [[ "$file" != *,* ]] || fail 'Trace/GT paths must not contain commas'
done

graph="${INDEX_PATH:-$INSERT_INDEX}"
first="$PREPARED_DIR/base_for_insert/base_${MODALITY1}_emb.fvecs"
second="$PREPARED_DIR/base_for_insert/base_${MODALITY2}_emb.fvecs"
check_active_index() {
    UPDATE_METHOD=active index_state check "$graph" "$first" "$second"
}

if [[ -e "$graph" || -L "$graph" ]]; then
    if ! check_active_index; then
        [[ -z "${INDEX_PATH:-}" ]] || fail 'INDEX_PATH must identify a recorded ACTIVE index for these inputs'
        graph="$PREPARED_DIR/active-index/ef${EF_BUILD}-r${R}-angle${ANGLE}/insert_initial.index"
        if [[ -e "$graph" || -L "$graph" ]] && ! check_active_index; then
            graph="$LOG_DIR/insert_initial.index"
        fi
    fi
fi
if [[ ! -e "$graph" ]]; then
    require_binary build_index
    printf 'Build shared ACTIVE index in %s\n' "$graph"
    if [[ "$DRY_RUN" == 0 ]]; then
        mkdir -p -- "$(dirname -- "$graph")"
        index_stage="$(mktemp -d -- "$(dirname -- "$graph")/.build-index.XXXXXXXX")"
        trap 'if [[ -n "${index_stage:-}" ]]; then
            rm -f -- "$index_stage/insert_initial.index"
            rmdir -- "$index_stage"
        fi' EXIT
        run_command "$BIN_DIR/build_index" "$first" "$second" "$index_stage/insert_initial.index" \
            "$EF_BUILD" "$R" "$THREADS" 1 1 --update-method active --angle "$ANGLE"
        ln -T -- "$index_stage/insert_initial.index" "$graph"
        UPDATE_METHOD=active index_state record "$graph" "$first" "$second"
    else
        run_command "$BIN_DIR/build_index" "$first" "$second" "$graph" \
            "$EF_BUILD" "$R" "$THREADS" 1 1 --update-method active --angle "$ANGLE"
    fi
fi
if [[ "$DRY_RUN" == 0 ]]; then
    check_active_index
fi
