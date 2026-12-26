"""Validate the prepared deletion workload used by the CL sweep."""
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sys


def verify(path, metadata):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if path.stat().st_size != metadata["bytes"] or digest.hexdigest() != metadata["sha256"]:
        raise ValueError(f"File differs from preparation manifest: {path}")


def main(dataset, prepared, modalities, rounds, k, seed, alpha_min, alpha_max):
    manifest = json.loads((prepared / "manifest.json").read_text())
    if (manifest["schema_version"] != 1 or manifest["modalities"] != modalities
            or manifest["rounds"] < rounds or manifest["k"] < k):
        raise ValueError("Prepared manifest does not cover the requested modalities, rounds and K")
    alpha = manifest["alpha"]
    if (Decimal(manifest["update_rate"]) != Decimal("0.01") or alpha["seed"] != seed
            or Decimal(str(alpha["min"])) != Decimal(alpha_min)
            or Decimal(str(alpha["max"])) != Decimal(alpha_max)):
        raise ValueError("Prepared manifest has different update or query weight settings")
    for split in ("base", "query"):
        for modality in modalities:
            name = f"{split}_{modality}_emb.fvecs"
            verify(dataset / name, manifest["inputs"][name])
    files = ["query_alpha.fvecs"]
    files.extend(f"delete/traces/round_{r:02d}_trace.bin" for r in range(rounds))
    files.extend(f"delete/gt/round_{r:02d}.ivecs" for r in range(rounds + 1))
    for name in files:
        verify(prepared / name, manifest["outputs"][name])


if __name__ == "__main__":
    dataset, prepared, m1, m2, rounds, k, seed, low, high = sys.argv[1:]
    try:
        main(Path(dataset), Path(prepared), [m1, m2], int(rounds), int(k), int(seed), low, high)
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as exc:
        sys.exit(f"CL preparation check failed: {exc}")
