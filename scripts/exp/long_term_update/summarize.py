"""Pair each sliding update with the search on its resulting window."""
import csv
import math
from pathlib import Path
import re
import sys


def parse(lines, rounds):
    state = None
    ops, recall = {}, {}
    for line in lines:
        if match := re.search(r"Start Search\(\s*(\d+) iter\)", line):
            state = int(match[1])
        elif match := re.search(r"NN accuracy:\s*(\S+)", line):
            value = float(match[1])
            if state is None or state in recall or not 0 <= value <= 1:
                raise ValueError(f"Invalid Recall for state {state}")
            recall[state] = value
        elif match := re.match(r"Update OPS:\s*(\S+)", line):
            value = float(match[1])
            if state not in recall or state in ops or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid Update OPS after state {state}")
            ops[state] = value
    if set(ops) != set(range(rounds)) or set(recall) != set(range(rounds + 1)):
        raise ValueError("Incomplete sliding update log")
    return [(r + 1, ops[r], recall[r + 1]) for r in range(rounds)]


def main():
    log = Path(sys.argv[1])
    with log.open() as stream:
        rows = parse(stream, int(sys.argv[2]))
    out = log.with_name("long_term.csv")
    with out.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["round", "update_ops", "recall"])
        writer.writerows(rows)
    print("Round\tUpdate OPS\tRecall")
    for r, ops, recall in rows:
        print(f"{r}\t{ops:g}\t{recall:g}")
    print(out)


if __name__ == "__main__":
    main()
