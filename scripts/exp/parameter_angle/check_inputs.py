"""Check the deletion and insertion inputs against their preparation manifest."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parameter_CL.check_inputs import main as check_deletion, verify


if __name__ == "__main__":
    dataset, prepared, m1, m2, rounds, k, seed, low, high = sys.argv[1:]
    prepared = Path(prepared)
    rounds = int(rounds)
    try:
        check_deletion(Path(dataset), prepared, [m1, m2], rounds, int(k), int(seed), low, high)
        outputs = json.loads((prepared / "manifest.json").read_text())["outputs"]
        files = [f"base_for_insert/base_{kind}_emb.fvecs" for kind in (m1, m2)]
        files.extend(f"insert/traces/round_{r:02d}_trace.bin" for r in range(rounds))
        files.extend(f"insert/gt/round_{r:02d}.ivecs" for r in range(rounds + 1))
        for name in files:
            verify(prepared / name, outputs[name])
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        sys.exit(f"Angle preparation check failed: {exc}")
