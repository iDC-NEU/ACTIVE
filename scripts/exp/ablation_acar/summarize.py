"""Compare ACTIVE and active_nofl static search results at matching L values."""
import argparse
import csv
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "operations"))
from summarize import parse_logs

L_VALUES = range(10, 201, 10)


def read_search(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = parse_logs([(text, "search")], expected_rounds=0)["search"]
    results = {}
    for row in rows:
        size = row["L"]
        if size not in L_VALUES or size in results:
            raise ValueError(f"{path}: unexpected or duplicate L={size}")
        recall, latency = row["recall"], row["latency_ms"]
        if row["K"] != 10 or not 0 <= recall <= 1:
            raise ValueError(f"{path}: invalid Recall@10 at L={size}")
        if latency is None or not math.isfinite(latency) or latency < 0:
            raise ValueError(f"{path}: missing or invalid latency at L={size}")
        results[size] = recall, format(latency, ".12g")
    missing = sorted(set(L_VALUES) - results.keys())
    if missing:
        raise ValueError(f"{path}: missing L values {missing}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, help="ACAR run directory")
    args = parser.parse_args()
    output = args.logs / "search.csv"
    try:
        active = read_search(args.logs / "search_active.log")
        nofl = read_search(args.logs / "search_nofl.log")
        with output.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["L", "active_recall", "active_latency_ms",
                             "active_nofl_recall", "active_nofl_latency_ms"])
            for size in L_VALUES:
                writer.writerow([size, *active[size], *nofl[size]])
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
