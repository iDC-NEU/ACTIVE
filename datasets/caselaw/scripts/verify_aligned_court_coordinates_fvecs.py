#!/usr/bin/env python3
"""Verify 2D court fvecs are finite and aligned with text-vector mappings."""
from __future__ import print_function

import argparse
import json
import math
import os
import struct


def verify_split(output_dir, split, geo_tag):
    text_path = os.path.join(output_dir, "caselaw_{}_text_resolvable.fvecs".format(split))
    mapping_path = os.path.join(output_dir, "caselaw_{}_text_to_original.u32".format(split))
    geo_path = os.path.join(output_dir, "caselaw_{}_geo_{}.fvecs".format(split, geo_tag))
    selected = os.path.getsize(mapping_path) // 4
    if os.path.getsize(mapping_path) % 4:
        raise RuntimeError("{} mapping byte size invalid".format(split))
    if os.path.getsize(geo_path) != selected * 12:
        raise RuntimeError("{} geo record count does not match mapping".format(split))
    text_bytes = os.path.getsize(text_path)
    if (selected and text_bytes % selected) or (not selected and text_bytes):
        raise RuntimeError("{} text fvecs size does not divide by selected count".format(split))
    record_bytes = text_bytes // selected if selected else 0
    text_dim = record_bytes // 4 - 1 if record_bytes else 0
    if record_bytes != (text_dim + 1) * 4:
        raise RuntimeError("{} invalid text fvec record size".format(split))
    unique = set()
    with open(geo_path, "rb") as source:
        for index in range(selected):
            raw = source.read(12)
            dimension, x, y = struct.unpack("<iff", raw)
            if dimension != 2 or not (math.isfinite(x) and math.isfinite(y)):
                raise RuntimeError("{} invalid geo vector at {}".format(split, index))
            unique.add(raw[4:])
    with open(text_path, "rb") as source:
        first_dim = struct.unpack("<i", source.read(4))[0] if selected else text_dim
    if first_dim != text_dim:
        raise RuntimeError("{} text dimension header mismatch".format(split))
    return {"split": split, "status": "PASS", "selected": selected,
            "text_dimension": text_dim, "geo_dimension": 2,
            "unique_float32_coordinates": len(unique),
            "mapping_alignment": "same record count and existing text mapping"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output-dir", required=True)
    p.add_argument("--geo-tag", default="fullname_100pct")
    args = p.parse_args()
    results = [verify_split(args.output_dir, split, args.geo_tag) for split in ("base", "query")]
    report = {"status": "PASS", "results": results}
    path = os.path.join(args.output_dir, "geo_{}_verification.json".format(args.geo_tag))
    with open(path, "w", encoding="utf-8") as output:
        json.dump(report, output, indent=2, sort_keys=True); output.write("\n")
    print(json.dumps(report, indent=2, sort_keys=True)); print("report={}".format(path))


if __name__ == "__main__":
    main()
