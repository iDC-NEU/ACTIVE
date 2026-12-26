#!/usr/bin/env python3
"""Extract 1536D text vectors for the same resolvable court subset."""

from __future__ import print_function

import argparse
import array
import json
import mmap
import os
import struct
import sys

from encode_resolvable_single_geo_fvecs import eligible_location
from encode_single_vector_court_geo import load_overrides, vector_counts


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="/mnt/nvme3/wz/dataset/caselaw_multivector")
    p.add_argument("--output-dir", default="/mnt/nvme3/wz/dataset/caselaw_resolvable_single")
    p.add_argument("--court-overrides")
    p.add_argument("--exclude-national", action="store_true")
    p.add_argument("--buffer-mb", type=int, default=64)
    p.add_argument("--progress-every", type=int, default=500000)
    return p.parse_args()


def source_info(path):
    with open(path, "rb") as f:
        header = f.read(12)
    if len(header) != 12:
        raise RuntimeError("Invalid source header")
    n, dimension, total = struct.unpack("<III", header)
    expected = 12 + n * 4 + total * dimension * 4
    if os.path.getsize(path) != expected:
        raise RuntimeError("Source size mismatch")
    return n, dimension, total, 12 + n * 4


def extract_split(args, split, overrides):
    metadata_path = os.path.join(args.root, "caselaw_{}_metadata.jsonl".format(split))
    source_path = os.path.join(args.root, "caselaw_{}_embeddings.bin".format(split))
    output_path = os.path.join(args.output_dir, "caselaw_{}_text_resolvable.fvecs".format(split))
    mapping_path = os.path.join(args.output_dir, "caselaw_{}_text_to_original.u32".format(split))
    n, dimension, total, vector_offset = source_info(source_path)
    vector_bytes = dimension * 4
    prefix = struct.pack("<i", dimension)
    counts = vector_counts(source_path)
    buffer_limit = args.buffer_mb * 1024 * 1024
    scanned = selected = flat_index = 0
    out_buffer = bytearray()
    map_buffer = bytearray()

    with open(source_path, "rb") as source:
        source_map = mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            with open(metadata_path, "r", encoding="utf-8") as metadata, open(
                output_path + ".part", "wb"
            ) as output, open(mapping_path + ".part", "wb") as mapping:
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
                    if count == 1 and eligible_location(
                        record, overrides, args.exclude_national
                    ) is not None:
                        start = vector_offset + flat_index * vector_bytes
                        out_buffer.extend(prefix)
                        out_buffer.extend(source_map[start : start + vector_bytes])
                        map_buffer.extend(struct.pack("<I", doc_id))
                        selected += 1
                    flat_index += count

                    if len(out_buffer) >= buffer_limit:
                        output.write(out_buffer)
                        mapping.write(map_buffer)
                        out_buffer = bytearray()
                        map_buffer = bytearray()
                    if args.progress_every and scanned % args.progress_every == 0:
                        print("{} scanned={:,} selected={:,}".format(
                            split, scanned, selected
                        ), flush=True)

                if out_buffer:
                    output.write(out_buffer)
                    mapping.write(map_buffer)
                output.flush()
                mapping.flush()
                os.fsync(output.fileno())
                os.fsync(mapping.fileno())
        finally:
            source_map.close()

    if scanned != n:
        raise RuntimeError("Metadata row count does not match embedding document count")
    if flat_index != total:
        raise RuntimeError("Consumed vector count mismatch")
    expected_output = selected * (4 + vector_bytes)
    if os.path.getsize(output_path + ".part") != expected_output:
        raise RuntimeError("Text fvecs size mismatch")
    if os.path.getsize(mapping_path + ".part") != selected * 4:
        raise RuntimeError("Text mapping size mismatch")
    os.replace(output_path + ".part", output_path)
    os.replace(mapping_path + ".part", mapping_path)
    print("{} complete: scanned={:,} selected={:,}".format(
        split, scanned, selected
    ), flush=True)
    return {
        "split": split, "scanned": scanned, "selected": selected,
        "dimension": dimension, "vector_path": output_path,
        "mapping_path": mapping_path,
    }


def main():
    args = parse_args()
    if args.buffer_mb <= 0:
        raise SystemExit("--buffer-mb must be positive")
    if not os.path.isdir(args.output_dir):
        os.makedirs(args.output_dir)
    overrides = load_overrides(args.court_overrides)
    results = [extract_split(args, split, overrides) for split in ("base", "query")]
    manifest = {
        "kind": "text vectors for resolvable single-vector court subset",
        "format": "fvecs", "exclude_national": args.exclude_national,
        "results": results,
    }
    path = os.path.join(args.output_dir, "resolvable_text_manifest.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write("\n")
    print("manifest={}".format(path))


if __name__ == "__main__":
    main()
