#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
root="$(cd -- "$here/../../.." && pwd -P)"
ops="$root/scripts/operations"
export ACTIVE_ROOT="$root" DATASET_DIR="$root/datasets/OpenImage"
export PREPARED_DIR="$DATASET_DIR/prepared" BUILD_DIR="$here/.build" BIN_DIR="$here/.build/test"
export LOG_DIR="${LOG_DIR:-$root/scripts/log/OpenImage/$(date +%Y%m%d-%H%M%S)-$$}"
export EF_BUILD=200 R=40 THREADS=32 ANGLE=10 K=10 STATIC_L=200 SEARCH_TYPE=0
export UPDATE_METHOD=active MODALITY1=img MODALITY2=text AUTO_BUILD=0 DRY_RUN=0 INDEX_BUILD_ANGLE=10
base=("$DATASET_DIR/base_img_emb.fvecs" "$DATASET_DIR/base_text_emb.fvecs")
check_search_data() {
    local file
    local -a missing=()
    for file in "${base[@]}" "$DATASET_DIR/query_img_emb.fvecs" "$DATASET_DIR/query_text_emb.fvecs" \
                "$PREPARED_DIR/query_alpha.fvecs" "$PREPARED_DIR/static_gt.ivecs"; do
        if [[ ! -f "$file" || ! -s "$file" || ! -r "$file" ]]; then
            missing+=("$file")
        fi
    done
    if (( ${#missing[@]} )); then
        {
            echo "Missing, empty or unreadable OpenImage files"
            printf '  %s\n' "${missing[@]}"
            echo "Provide the four base and query vectors before preparing data."
            if [[ -e "$PREPARED_DIR" ]]; then
                echo "Restore the missing files or move the existing prepared directory aside before regenerating."
            fi
            printf '  python3 %q %q --long-term-rounds 0\n' "$root/scripts/data_tools/prepare.py" "$DATASET_DIR"
        } >&2
        return 1
    fi
}

compile_targets() {
    cmake -S "$root" -B "$BUILD_DIR" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF
    cmake --build "$BUILD_DIR" --parallel "${BUILD_JOBS:-4}" --target "$@"
}

index_state() {
    python3 -B "$ops/index_state.py" "$1" "$here/$2.index" "${base[@]}" "$EF_BUILD" "$R" \
        --update-method active --angle "$ANGLE"
}
