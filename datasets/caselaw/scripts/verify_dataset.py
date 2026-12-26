#!/usr/bin/env python3
"""Stream every text/loc record; check dimensions, finiteness and ordered mapping."""
import argparse
import json
from pathlib import Path
import struct
import math


def verify(out):
    result = {}
    for split in ("base", "query"):
        mapping = out / "metadata" / f"caselaw_{split}_text_to_original.u32"
        if mapping.stat().st_size % 4:
            raise ValueError(f"Invalid mapping size: {mapping}")
        n = mapping.stat().st_size // 4
        if not n:
            raise ValueError(f"Empty dataset: {split}")
        previous = -1
        with mapping.open("rb") as f:
            while True:
                chunk = f.read(4 * 65536)
                if not chunk:
                    break
                for (index,) in struct.iter_unpack("<I", chunk):
                    if index <= previous:
                        raise ValueError(f"Mapping not strictly increasing: {split}")
                    previous = index
        for kind, dim, filename in (
            ("text", 1536, f"{split}_text_emb.fvecs"),
            ("loc", 2, f"{split}_loc_emb.fvecs"),
        ):
            path = out / filename
            record_size = 4 * (dim + 1)
            if path.stat().st_size != n * record_size:
                raise ValueError(f"Unexpected size: {path}")
            decoder = struct.Struct("<i" + "f" * dim)
            with path.open("rb") as f:
                seen = 0
                while True:
                    block = f.read(record_size * 1024)
                    if not block:
                        break
                    for row in decoder.iter_unpack(block):
                        if row[0] != dim or not all(map(math.isfinite, row[1:])):
                            raise ValueError(f"Invalid vector: {split}/{kind}/{seen}")
                        seen += 1
            print(f"PASS {split}/{kind}: {seen} rows, dimension={dim}", flush=True)
        result[split] = {"rows": n, "text_dimension": 1536, "loc_dimension": 2}
    report = {"status": "PASS", "results": result,
              "scope": "all vector headers and finite values; counts and ordered mappings; not source byte comparison"}
    (out / "metadata" / "text_loc_verification.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output-dir", required=True, type=Path)
    verify(p.parse_args().output_dir)
