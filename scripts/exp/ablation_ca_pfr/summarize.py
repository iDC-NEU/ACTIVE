#!/usr/bin/env python3
"""Summarize the four CA-PFR threshold settings."""
import argparse
import csv
from fractions import Fraction
from pathlib import Path
import math
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "operations"))
from summarize import ACCURACY, ROUND, SEARCH_STATE, UPDATE, parse_logs


ROUNDS = 90
VARIANTS = {
    "mild": ("Mild", "1", "1"),
    "moderate": ("+Moderate", "1/3", "1"),
    "severe": ("+Severe", "1/3", "1/2"),
    "mild_severe": ("Mild+Severe", "1/3", "1/3"),
}


def verified_rounds(content):
    """Count unique and correctly indexed measurements in the update log."""
    ops, recall = {}, {}
    trace_round, state = None, None
    for line in content.splitlines():
        if match := ROUND.search(line):
            trace_round = int(match[1])
        if match := SEARCH_STATE.search(line):
            state = int(match[1])
        if (match := UPDATE.search(line)) and match[1].lower() == "delete":
            ops[trace_round] = ops.get(trace_round, 0) + 1
        if ACCURACY.search(line):
            recall[state] = recall.get(state, 0) + 1
    return ops, recall


def collect(directory, key):
    label, cl1, cl2 = VARIANTS[key]
    directory = directory / key
    exit_code = int((directory / "exit_code").read_text())
    log = directory / "delete.log"
    content = log.read_text() if log.is_file() else ""
    report = parse_logs([(content, "delete")], expected_rounds=ROUNDS)
    ops_counts, recall_counts = verified_rounds(content)
    rounds = []
    for row in report["delete"]["rounds"]:
        ops = row["ops_per_second"]
        recall = row["recall_after"]
        seconds = row["update_seconds"]
        count = row["count"]
        if (ops_counts.get(row["trace_round"]) != 1 or not count or seconds is None
                or not math.isfinite(seconds) or seconds <= 0
                or ops is None or not math.isfinite(ops) or ops <= 0):
            ops, seconds, count = None, None, None
        if recall_counts.get(row["round"]) != 1 or recall is None or not 0 <= recall <= 1:
            recall = None
        rounds.append((row["round"], ops, recall, seconds, count))
    complete = sum(ops is not None and recall is not None for _, ops, recall, _, _ in rounds)
    valid = (exit_code == 0 and complete == ROUNDS
             and set(ops_counts) == set(range(ROUNDS)) and set(recall_counts) == set(range(ROUNDS + 1))
             and recall_counts.get(0) == 1)
    summary = (label, cl1, cl2, "complete" if valid else "incomplete", exit_code, complete,
               sum(row[4] for row in rounds) / sum(row[3] for row in rounds) if valid else None,
               rounds[-1][2] if valid else None)
    return summary, [(label, cl1, cl2, *row[:3]) for row in rounds]


def write_csv(path, header, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_dir", type=Path, nargs="?")
    parser.add_argument("--variants", nargs="+", choices=tuple(VARIANTS), default=tuple(VARIANTS))
    parser.add_argument("--grid", action="store_true")
    args = parser.parse_args()
    if len(set(args.variants)) != len(args.variants):
        parser.error("Variants must be unique")
    if args.grid:
        for key in args.variants:
            _, cl1, cl2 = VARIANTS[key]
            print(key, format(float(Fraction(cl1)), ".17g"), format(float(Fraction(cl2)), ".17g"))
        return
    if args.log_dir is None:
        parser.error("Specify the experiment log directory")

    summaries, timeline = [], []
    try:
        for key in args.variants:
            result, rounds = collect(args.log_dir, key)
            summaries.append(result)
            timeline.extend(rounds)
        write_csv(args.log_dir / "summary.csv",
                  ("variant", "cl_1", "cl_2", "status", "exit_code", "completed_rounds",
                   "aggregate_delete_ops", "recall_at_10_after_90"), summaries)
        write_csv(args.log_dir / "per_round.csv",
                  ("variant", "cl_1", "cl_2", "round", "delete_ops", "recall_at_10"), timeline)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"CA-PFR summary failed: {exc}\n")
    print(f"Wrote summary.csv and per_round.csv to {args.log_dir}")
    if any(row[3] != "complete" for row in summaries):
        parser.exit(1, "Some CA-PFR variants did not complete all rounds\n")


if __name__ == "__main__":
    main()
