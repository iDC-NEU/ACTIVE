#!/usr/bin/env python3
"""Encode 2D court coordinates aligned to existing resolvable text fvecs."""
from __future__ import print_function

import argparse
import array
import csv
import json
import math
import os
import struct
import unicodedata


def normalize(value):
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(value.split())


def load_coordinates(path):
    result = {}
    with open(path, "r", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            name = normalize(row.get("court_full_name"))
            if not name:
                continue
            xy = (float(row["x"]), float(row["y"]), row.get("coordinate_level", ""))
            if name in result and result[name][:2] != xy[:2]:
                raise RuntimeError("duplicate court name has different coordinates: {}".format(name))
            result[name] = xy
    return result


def load_u32(path):
    values = array.array("I")
    with open(path, "rb") as source:
        values.fromfile(source, os.path.getsize(path) // 4)
    if values.itemsize != 4:
        raise RuntimeError("platform unsigned-int size is not 4")
    if struct.pack("=I", 1) != struct.pack("<I", 1):
        values.byteswap()
    return values


def encode_split(args, split, coordinates):
    metadata_path = os.path.join(args.root, "caselaw_{}_metadata.jsonl".format(split))
    mapping_path = os.path.join(args.output_dir, "caselaw_{}_text_to_original.u32".format(split))
    output_path = os.path.join(args.output_dir, "caselaw_{}_geo_{}.fvecs".format(split, args.output_tag))
    targets = load_u32(mapping_path)
    target_index = 0
    logical_id = 0
    levels = {}
    unique_xy = set()
    buffer = bytearray()
    buffer_limit = args.buffer_mb * 1024 * 1024

    with open(metadata_path, "r", encoding="utf-8") as metadata, open(output_path + ".part", "wb") as output:
        for line in metadata:
            if not line.strip():
                continue
            if target_index < len(targets) and logical_id == targets[target_index]:
                record = json.loads(line)
                name = normalize(record.get("court_full_name"))
                if name not in coordinates:
                    raise RuntimeError("coordinate missing for doc {} court {!r}".format(logical_id, record.get("court_full_name")))
                x, y, level = coordinates[name]
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise RuntimeError("non-finite coordinate for {!r}".format(record.get("court_full_name")))
                packed = struct.pack("<ff", x, y)
                buffer.extend(struct.pack("<i", 2)); buffer.extend(packed)
                unique_xy.add(packed)
                levels[level] = levels.get(level, 0) + 1
                target_index += 1
                if len(buffer) >= buffer_limit:
                    output.write(buffer); buffer = bytearray()
            logical_id += 1
            if args.progress_every and logical_id % args.progress_every == 0:
                print("{} scanned={:,} encoded={:,}/{:,}".format(split, logical_id, target_index, len(targets)), flush=True)
        if buffer:
            output.write(buffer)
        output.flush(); os.fsync(output.fileno())

    if target_index != len(targets):
        raise RuntimeError("mapping contains document IDs beyond metadata")
    if os.path.getsize(output_path + ".part") != len(targets) * 12:
        raise RuntimeError("fvecs size mismatch")
    os.replace(output_path + ".part", output_path)
    result = {"split": split, "selected": len(targets), "dimension": 2,
              "unique_float32_coordinates": len(unique_xy), "levels": levels,
              "vector_path": output_path, "aligned_mapping_path": mapping_path}
    print("{} complete: encoded={:,} unique_coordinates={:,}".format(split, len(targets), len(unique_xy)), flush=True)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="/mnt/nvme3/wz/dataset/caselaw_multivector")
    p.add_argument("--output-dir", default="/mnt/nvme3/wz/dataset/caselaw_resolvable_single")
    p.add_argument("--coordinate-csv", required=True)
    p.add_argument("--output-tag", default="fullname_100pct")
    p.add_argument("--buffer-mb", type=int, default=16)
    p.add_argument("--progress-every", type=int, default=500000)
    args = p.parse_args()
    coordinates = load_coordinates(args.coordinate_csv)
    results = [encode_split(args, split, coordinates) for split in ("base", "query")]
    manifest = {"kind": "real/search-first court fullname coordinates aligned to text vectors",
                "coordinate_csv": os.path.abspath(args.coordinate_csv), "results": results}
    path = os.path.join(args.output_dir, "geo_{}_manifest.json".format(args.output_tag))
    with open(path, "w", encoding="utf-8") as output:
        json.dump(manifest, output, indent=2, sort_keys=True); output.write("\n")
    print("manifest={}".format(path))


if __name__ == "__main__":
    main()
