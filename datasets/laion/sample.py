#!/usr/bin/env python3
"""Uniformly sample paired LAION embeddings and export disjoint base/query fvecs."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import re

import numpy as np

HERE = Path(__file__).resolve().parent


def discover(raw, modality):
    result = {}
    for path in (raw / (modality + "_emb")).glob("*.npy"):
        match = re.fullmatch(modality + r"_emb_(\d+)\.npy", path.name)
        if match:
            index = int(match[1])
            if index in result:
                raise ValueError(f"Duplicate shard ID: {index}")
            if Path(str(path) + ".aria2").exists():
                raise ValueError(f"Incomplete download: {path}")
            result[index] = path
    if not result:
        raise ValueError(f"No {modality} shards under {raw}")
    return result


def load(path):
    value = np.load(path, mmap_mode="r", allow_pickle=False)
    if value.ndim != 2 or value.shape[1] != 512 or value.dtype.kind != "f":
        raise ValueError(f"Expected a floating-point N x 512 array: {path}")
    return value


def write_vectors(stream, source, indices):
    values = np.asarray(source[indices], dtype="<f4")
    if not np.isfinite(values).all():
        raise ValueError("Selected embedding contains nonfinite values")
    records = np.empty((len(indices), 513), dtype="<f4")
    records.view("<i4")[:, 0] = 512
    records[:, 1:] = values
    stream.write(records.tobytes())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw-dir", type=Path, default=HERE / "data/raw")
    p.add_argument("--output-dir", type=Path, default=HERE / "data/prepared")
    p.add_argument("--base-count", type=int, default=10_642_155)
    p.add_argument("--query-count", type=int, default=1000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--batch-size", type=int, default=4096)
    args = p.parse_args()
    if min(args.base_count, args.query_count, args.batch_size) <= 0 or args.seed < 0:
        p.error("Counts and batch size must be positive; seed must be nonnegative")
    image, text = discover(args.raw_dir, "img"), discover(args.raw_dir, "text")
    if image.keys() != text.keys():
        p.error("Image/text shard IDs differ")
    plan_path = args.raw_dir / "download_manifest.json"
    if plan_path.exists():
        plan = json.loads(plan_path.read_text())
        if not plan.get("complete") or set(plan["shard_ids"]) != set(image):
            p.error("Download plan is incomplete or source shards are missing; finish download.py first")
    shards = []
    total = 0
    for index in sorted(image):
        a, b = load(image[index]), load(text[index])
        if a.shape != b.shape:
            raise ValueError(f"Image/text shape mismatch in shard {index}: {a.shape} vs {b.shape}")
        shards.append({"id": index, "rows": int(a.shape[0]), "offset": total})
        total += int(a.shape[0])
        del a, b
    needed = args.base_count + args.query_count
    if needed > total:
        p.error(f"Need {needed} distinct pairs, but found {total}")
    # Refuse overwrite, including partially generated outputs from an earlier run.
    args.output_dir.mkdir(parents=True, exist_ok=False)
    metadata = args.output_dir / "metadata"
    metadata.mkdir()
    rng = np.random.Generator(np.random.PCG64(args.seed))
    remaining, population, query_remaining = needed, total, args.query_count
    with ExitStack() as stack:
        streams = {(split, modality): stack.enter_context(
            (args.output_dir / f"{split}_{modality}_emb.fvecs").open("xb"))
            for split in ("base", "query") for modality in ("img", "text")}
        mappings = {split: stack.enter_context((metadata / f"{split}_original_ids.u64").open("xb"))
                    for split in ("base", "query")}
        for shard in shards:
            n, index = shard["rows"], shard["id"]
            # Allocate a uniform global sample across unequal-sized shards.
            count = int(rng.hypergeometric(n, population - n, remaining)) if remaining else 0
            queries = int(rng.hypergeometric(count, remaining - count, query_remaining)) if query_remaining else 0
            rows = np.sort(rng.choice(n, size=count, replace=False))
            query_mask = np.zeros(count, dtype=bool)
            query_mask[rng.choice(count, size=queries, replace=False)] = True
            remaining -= count
            population -= n
            query_remaining -= queries
            a, b = load(image[index]), load(text[index])
            for split, selected in (("base", rows[~query_mask]), ("query", rows[query_mask])):
                for start in range(0, len(selected), args.batch_size):
                    local = selected[start:start + args.batch_size]
                    # Exactly the same row indices and order for image and text.
                    write_vectors(streams[split, "img"], a, local)
                    write_vectors(streams[split, "text"], b, local)
                    global_ids = np.asarray(local + shard["offset"], dtype="<u8")
                    mappings[split].write(global_ids.tobytes())
            del a, b
            print(f"Shard {index}: selected={count}, query={queries}", flush=True)
    for split, count in (("base", args.base_count), ("query", args.query_count)):
        for modality in ("img", "text"):
            path = args.output_dir / f"{split}_{modality}_emb.fvecs"
            if path.stat().st_size != count * 513 * 4:
                raise ValueError(f"Unexpected output size: {path}")
    manifest = {"seed": args.seed, "rng": "PCG64", "numpy_version": np.__version__,
                "population": total, "base_count": args.base_count, "query_count": args.query_count,
                "dimension": 512, "shards": shards, "raw_dir": str(args.raw_dir.resolve()),
                "sampling": "uniform without replacement; disjoint base/query; shared image/text indices",
                "order": "numeric shard ID, then original row ID"}
    (metadata / "sampling_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Completed: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
