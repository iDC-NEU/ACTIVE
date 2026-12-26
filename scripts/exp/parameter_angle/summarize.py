#!/usr/bin/env python3
"""Summarize deletion and insertion metrics for each tested update angle."""
import argparse
import csv
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "operations"))
from summarize import ROUND, UPDATE, parse_logs


ANGLES = (10, 30, 50, 70, 90)
ROUNDS = 5


def metrics(log, mode):
    content = log.read_text()
    seen = set()
    round_number = None
    for line in content.splitlines():
        if match := ROUND.search(line):
            round_number = int(match[1])
        if (match := UPDATE.search(line)) and match[1].lower() == mode:
            if round_number not in range(ROUNDS) or round_number in seen:
                raise ValueError(f"Unexpected or duplicate round in {log}")
            seen.add(round_number)
    if len(seen) != ROUNDS:
        raise ValueError(f"Expected {ROUNDS} update rounds in {log}")

    report = parse_logs([(content, mode)], expected_rounds=ROUNDS)
    if any(warning.startswith(f"Duplicate {mode} search state") for warning in report["warnings"]):
        raise ValueError(f"Duplicate recall measurements in {log}")
    results = []
    for row in report[mode]["rounds"]:
        ops, recall = row["ops_per_second"], row["recall_after"]
        if ops is None or recall is None or not math.isfinite(ops) or ops <= 0 or not 0 <= recall <= 1:
            raise ValueError(f"Invalid metrics in {log} for round {row['round']}")
        results.append((ops, recall))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_dir", type=Path)
    parser.add_argument("--angles", nargs="+", type=int, choices=ANGLES, default=ANGLES)
    args = parser.parse_args()
    if len(set(args.angles)) != len(args.angles):
        parser.error("Angles must be unique")
    tables = [[] for _ in range(ROUNDS)]
    try:
        for angle in args.angles:
            directory = args.log_dir / f"angle_{angle:02d}"
            deletes = metrics(directory / "delete.log", "delete")
            inserts = metrics(directory / "insert.log", "insert")
            for table, deleted, inserted in zip(tables, deletes, inserts):
                table.append((angle, *deleted, *inserted))

        for number, table in enumerate(tables, 1):
            path = args.log_dir / f"round_{number:02d}.csv"
            with path.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("angle", "delete_ops", "delete_recall_after",
                                 "insert_ops", "insert_recall_after"))
                writer.writerows(table)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Angle summary failed: {exc}\n")
    print(f"Wrote {len(tables)} round CSVs to {args.log_dir}")


if __name__ == "__main__":
    main()
