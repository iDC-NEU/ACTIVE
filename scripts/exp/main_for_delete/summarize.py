"""Summarize the OpenImage delete benchmark."""
import argparse
import csv
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "operations"))
from summarize import ROUND, UPDATE, parse_logs

ROUNDS = 10
METHODS = ("deg", "deg_freshdiskann", "active")
COUNTS = re.compile(r"(insert|delete) cmp counts:\s+(-?\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*")


def read_method(directory, method):
    mode = "delete"
    path = directory / f"{method}.log"
    text = path.read_text()
    counts = {}
    updates = set()
    current = None
    for line in text.splitlines():
        if match := ROUND.search(line):
            current = int(match[1])
        if match := COUNTS.fullmatch(line):
            if (match[1] != mode or current not in range(ROUNDS) or current in counts
                    or int(match[3]) + int(match[4]) != int(match[5])):
                raise ValueError(f"Invalid comparison counts in {path} at trace {current}")
            counts[current] = int(match[5])
        if match := UPDATE.search(line):
            if match[1].lower() != mode or current not in range(ROUNDS) or current in updates:
                raise ValueError(f"Unexpected update in {path} at trace {current}")
            updates.add(current)
    result = parse_logs([(text, mode)], expected_rounds=ROUNDS)
    block = result[mode]
    if len(counts) != ROUNDS or len(updates) != ROUNDS or not block["initial_state"]:
        raise ValueError(f"Incomplete measurements in {path}")
    if any(w.startswith(f"Duplicate {mode} search state") for w in result["warnings"]):
        raise ValueError(f"Duplicate recall in {path}")
    rows = []
    for row in block["rounds"]:
        ops, recall = row["ops_per_second"], row["recall_after"]
        if (not ops or not math.isfinite(ops) or ops <= 0 or row["count"] <= 0
                or not 0 < row["update_seconds"] < math.inf or row["K"] != 10
                or row["L"] != 100 or recall is None or not 0 <= recall <= 1):
            raise ValueError(f"Invalid metrics in {path} at round {row['round']}")
        rows.append((method, row["round"], 32, ops, recall, counts[row["trace_round"]]))
    total = sum(counts.values())
    summary = (method, 32, ROUNDS, block["aggregate_ops_per_second"],
               sum(r[4] for r in rows) / ROUNDS, rows[-1][4], total, total / ROUNDS)
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    details, summaries = [], []
    try:
        for method in METHODS:
            rows, summary = read_method(args.directory, method)
            details.extend(rows)
            summaries.append(summary)
        for name, header, rows in (
            ("per_round", "method round threads ops recall cmp_counts", details),
            ("summary", "method threads rounds ops avg_recall final_recall total_cmp_counts avg_cmp_counts", summaries),
        ):
            with (args.directory / f"{name}.csv").open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(header.split())
                writer.writerows(rows)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Summary failed: {exc}\n")
    print(f"Results in {args.directory}")


if __name__ == "__main__":
    main()
