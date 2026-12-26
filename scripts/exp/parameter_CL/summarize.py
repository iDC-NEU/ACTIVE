#!/usr/bin/env python3
"""Collect the deletion results for the CL grid."""
import argparse
import csv
from fractions import Fraction
import math
from pathlib import Path
import sys

OPERATIONS = Path(__file__).resolve().parents[2] / "operations"
sys.path.insert(0, str(OPERATIONS))
from summarize import ROUND, UPDATE, parse_logs


ROUNDS = 10
VALUES = tuple(map(Fraction, ("0", "1/3", "1/2", "2/3", "1")))


def grid():
    for cl2 in VALUES:
        for cl1 in VALUES:
            if cl1 <= cl2:
                first, second = str(cl1), str(cl2)
                label = f"cl1_{first.replace('/', '_')}_cl2_{second.replace('/', '_')}"
                yield label, cl1, cl2


def collect(root):
    tables = [[] for _ in range(ROUNDS)]
    expected = set(range(ROUNDS))
    for label, cl1, cl2 in grid():
        log = root / label / "delete.log"
        content = log.read_text()
        seen = set()
        trace_round = None
        for line in content.splitlines():
            if match := ROUND.search(line):
                trace_round = int(match[1])
            if (match := UPDATE.search(line)) and match[1].lower() == "delete":
                if trace_round not in expected or trace_round in seen:
                    raise ValueError(f"Unexpected or duplicate deletion round in {log}")
                seen.add(trace_round)
        if seen != expected:
            raise ValueError(f"Expected {ROUNDS} deletion rounds in {log}")
        result = parse_logs([(content, "delete")], expected_rounds=ROUNDS)
        if any(warning.startswith("Duplicate delete search state") for warning in result["warnings"]):
            raise ValueError(f"Duplicate recall measurements in {log}")
        for table, row in zip(tables, result["delete"]["rounds"]):
            ops, recall = row["ops_per_second"], row["recall_after"]
            if ops is None or recall is None or not math.isfinite(ops) or ops <= 0 or not 0 <= recall <= 1:
                raise ValueError(f"Invalid metrics in {log} for round {row['round']}")
            table.append((str(cl1), str(cl2), ops, recall))
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_dir", nargs="?", type=Path)
    parser.add_argument("--grid", action="store_true", help="Print the sweep configuration")
    args = parser.parse_args()
    if args.grid:
        for label, cl1, cl2 in grid():
            print(label, cl1, cl2, format(float(cl1), ".17g"), format(float(cl2), ".17g"))
        return
    if args.log_dir is None:
        parser.error("Specify the sweep log directory")
    try:
        tables = collect(args.log_dir)
        for number, table in enumerate(tables, 1):
            path = args.log_dir / f"round_{number:02d}.csv"
            with path.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("cl_1", "cl_2", "delete_ops", "recall_after"))
                writer.writerows(table)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"CL summary failed: {exc}\n")
    print(f"Wrote {len(tables)} round CSVs to {args.log_dir}")


if __name__ == "__main__":
    main()
