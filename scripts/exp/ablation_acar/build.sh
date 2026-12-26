#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/common.sh"
for file in "${base[@]}"; do
    [[ -s "$file" ]] || { echo "Missing base file $file" >&2; exit 1; }
done
missing=()
for variant in nofl active; do
    graph="$here/$variant.index"
    if [[ -e "$graph" || -L "$graph" ]]; then
        index_state check "$variant"
        echo "Reusing $graph"
    else
        missing+=("$variant")
    fi
done
(( ${#missing[@]} )) || exit 0
mkdir -p "$LOG_DIR"
compile_targets build_index
for variant in "${missing[@]}"; do
    graph="$here/$variant.index"
    temp="$(mktemp "$graph.XXXXXXXX")"
    trap 'rm -f -- "$temp"' EXIT
    if [[ "$variant" == nofl ]]; then
        "${CXX:-c++}" -std=c++20 -O3 -DNDEBUG -DINFO -march=native -fopenmp \
            -I"$root/include" "$here/build_nofl.cpp" "$BUILD_DIR/src/libSTKQ.a" \
            -ltbb -o "$BIN_DIR/build_nofl"
        "$BIN_DIR/build_nofl" "${base[@]}" "$temp" 2>&1 | tee "$LOG_DIR/build_nofl.log"
    else
        "$BIN_DIR/build_index" "${base[@]}" "$temp" "$EF_BUILD" "$R" "$THREADS" 1 1 \
            --update-method active --angle "$ANGLE" 2>&1 | tee "$LOG_DIR/build_active.log"
    fi
    [[ -s "$temp" ]] || { echo "Empty index for $variant" >&2; exit 1; }
    mv -- "$temp" "$graph"
    trap - EXIT
    index_state record "$variant"
done
