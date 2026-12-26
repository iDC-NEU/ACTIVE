#!/usr/bin/env python3
"""Encode resolvable count==1 Caselaw courts to aligned 2D fvecs."""

from __future__ import print_function

import argparse
import json
import os
import struct

from encode_single_vector_court_geo import (
    latlon_to_xy,
    load_overrides,
    resolve_location,
    vector_counts,
)


def args_parser():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="/mnt/nvme3/wz/dataset/caselaw_multivector")
    p.add_argument("--output-dir", default="/mnt/nvme3/wz/dataset/caselaw_resolvable_single")
    p.add_argument("--scale-km", type=float, default=5000.0)
    p.add_argument("--court-overrides")
    p.add_argument("--exclude-national", action="store_true")
    p.add_argument("--buffer-mb", type=int, default=16)
    p.add_argument("--progress-every", type=int, default=500000)
    return p


def eligible_location(record, overrides, exclude_national):
    lat, lon, method, valid = resolve_location(
        record.get("court_jurisdiction") or "",
        record.get("court_full_name") or "",
        overrides,
    )
    if not valid:
        return None
    if exclude_national and method == "federal_national":
        return None
    return lat, lon, method


def encode_split(args, split, overrides):
    metadata_path = os.path.join(args.root, "caselaw_{}_metadata.jsonl".format(split))
    embedding_path = os.path.join(args.root, "caselaw_{}_embeddings.bin".format(split))
    vector_path = os.path.join(args.output_dir, "caselaw_{}_geo_resolvable.fvecs".format(split))
    mapping_path = os.path.join(args.output_dir, "caselaw_{}_geo_to_original.u32".format(split))
    buffer_limit = args.buffer_mb * 1024 * 1024
    counts = vector_counts(embedding_path)
    scanned = single = selected = 0
    methods = {}
    out_buffer = bytearray()
    map_buffer = bytearray()

    with open(metadata_path, "r", encoding="utf-8") as metadata, open(
        vector_path + ".part", "wb"
    ) as vectors, open(mapping_path + ".part", "wb") as mapping:
        for line in metadata:
            if not line.strip():
                continue
            try:
                count = next(counts)
            except StopIteration:
                raise RuntimeError("Metadata has more rows than embeddings")
            record = json.loads(line)
            doc_id = scanned
            scanned += 1
            if count != 1:
                continue
            single += 1
            location = eligible_location(record, overrides, args.exclude_national)
            if location is None:
                continue
            lat, lon, method = location
            x, y = latlon_to_xy(lat, lon, args.scale_km)
            out_buffer.extend(struct.pack("<iff", 2, x, y))
            map_buffer.extend(struct.pack("<I", doc_id))
            methods[method] = methods.get(method, 0) + 1
            selected += 1

            if len(out_buffer) >= buffer_limit:
                vectors.write(out_buffer)
                mapping.write(map_buffer)
                out_buffer = bytearray()
                map_buffer = bytearray()
            if args.progress_every and scanned % args.progress_every == 0:
                print("{} scanned={:,} selected={:,}".format(split, scanned, selected), flush=True)

        if out_buffer:
            vectors.write(out_buffer)
            mapping.write(map_buffer)
        vectors.flush()
        mapping.flush()
        os.fsync(vectors.fileno())
        os.fsync(mapping.fileno())

    try:
        next(counts)
        raise RuntimeError("Embeddings have more documents than metadata")
    except StopIteration:
        pass

    expected_vector_bytes = selected * 12
    expected_mapping_bytes = selected * 4
    if os.path.getsize(vector_path + ".part") != expected_vector_bytes:
        raise RuntimeError("Geo fvecs size mismatch")
    if os.path.getsize(mapping_path + ".part") != expected_mapping_bytes:
        raise RuntimeError("Geo mapping size mismatch")
    os.replace(vector_path + ".part", vector_path)
    os.replace(mapping_path + ".part", mapping_path)
    print("{} complete: scanned={:,} single={:,} selected={:,}".format(
        split, scanned, single, selected
    ), flush=True)
    return {
        "split": split, "scanned": scanned, "single": single, "selected": selected,
        "dimension": 2, "vector_path": vector_path, "mapping_path": mapping_path,
        "methods": methods,
    }


def main():
    args = args_parser().parse_args()
    if args.scale_km <= 0 or args.buffer_mb <= 0:
        raise SystemExit("scale and buffer must be positive")
    if not os.path.isdir(args.output_dir):
        os.makedirs(args.output_dir)
    overrides = load_overrides(args.court_overrides)
    results = [encode_split(args, split, overrides) for split in ("base", "query")]
    manifest = {
        "kind": "resolvable single-vector court geography",
        "format": "fvecs", "dimension": 2, "scale_km": args.scale_km,
        "exclude_national": args.exclude_national, "results": results,
    }
    path = os.path.join(args.output_dir, "resolvable_geo_manifest.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write("\n")
    print("manifest={}".format(path))


if __name__ == "__main__":
    main()
