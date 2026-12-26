"""Check sliding traces and ground truth against the full base and queries."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys


def shape(path):
    with path.open("rb") as stream:
        dim, = struct.unpack("<I", stream.read(4))
    rows, remainder = divmod(path.stat().st_size, 4 * (dim + 1))
    if not dim or not rows or remainder:
        raise ValueError(f"Invalid vector file {path}")
    return rows, dim


def check(k, inputs, traces, truth):
    base, second, query, other, alpha = map(shape, inputs)
    if base[0] != second[0] or query[0] != other[0] or alpha != (query[0], 1):
        raise ValueError("Inconsistent base, query or alpha counts")
    if base[1] != query[1] or second[1] != other[1]:
        raise ValueError("Base and query dimensions differ")
    start, width = 0, base[0] // 2
    for r, path in enumerate(truth):
        end = start + width
        rows, dim = shape(path)
        if rows != query[0] or dim < k or k > width:
            raise ValueError(f"Wrong ground truth shape in {path}")
        record = struct.Struct(f"<{dim + 1}I")
        with path.open("rb") as stream:
            for _ in range(rows):
                row = record.unpack(stream.read(record.size))
                ids = row[1:k + 1]
                if row[0] != dim or min(ids) < start or max(ids) >= end or len(set(ids)) != k:
                    raise ValueError(f"Invalid top-{k} IDs for window [{start}, {end}) in {path}")
        if r == len(traces):
            break
        trace = traces[r]
        with trace.open("rb") as stream:
            batch, = struct.unpack("<I", stream.read(4))
        if not 0 < batch < width or end + batch > base[0] or trace.stat().st_size != 4 + 8 * batch:
            raise ValueError(f"Invalid sliding batch or trace length in {trace}")
        with trace.open("rb") as stream:
            stream.seek(4)
            for first in (start, end):
                for offset in range(0, batch, 16384):
                    count = min(batch - offset, 16384)
                    ids = struct.iter_unpack("<i", stream.read(4 * count))
                    if any(value != first + offset + i for i, (value,) in enumerate(ids)):
                        raise ValueError(f"Unexpected sliding IDs in {trace}")
        start += batch


def verify_hash(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"File differs from preparation manifest: {path}")


def check_manifest(path, rounds, k, inputs, traces, truth):
    manifest = json.loads(path.read_text())
    if (manifest["schema_version"] != 1 or manifest["long_term_rounds"] < rounds
            or manifest["k"] < k):
        raise ValueError(f"Preparation manifest does not cover the requested rounds and K: {path}")
    modalities = [p.name[len("base_"):-len("_emb.fvecs")] for p in inputs[:2]]
    if manifest["modalities"] != modalities:
        raise ValueError(f"Modality order differs from preparation manifest: {path}")
    for source in inputs[:4]:
        verify_hash(source, manifest["inputs"][source.name]["sha256"])
    prepared = path.parent
    initial_base = [prepared / folder / base.name
                    for folder in ("base_for_insert", "base_for_long_term") for base in inputs[:2]]
    for output in [inputs[4], *initial_base, *traces, *truth]:
        verify_hash(output, manifest["outputs"][str(output.relative_to(prepared))]["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("rounds", type=int)
    parser.add_argument("k", type=int)
    parser.add_argument("paths", type=Path, nargs="+")
    args = parser.parse_args()
    if args.rounds <= 0 or args.k <= 0 or len(args.paths) != 6 + 2 * args.rounds:
        parser.error("Expected five vector inputs, one trace per round and one GT per state")
    inputs = args.paths[:5]
    traces = args.paths[5:5 + args.rounds]
    truth = args.paths[5 + args.rounds:]
    try:
        if args.manifest:
            check_manifest(args.manifest, args.rounds, args.k, inputs, traces, truth)
        check(args.k, inputs, traces, truth)
    except (OSError, ValueError, KeyError, TypeError, struct.error) as exc:
        sys.exit(f"Sliding input check failed: {exc}")
