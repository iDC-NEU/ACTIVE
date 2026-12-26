#!/usr/bin/env python3
"""Record/check index input paths, file metadata, and construction settings."""
import argparse
import json
from pathlib import Path
import sys


def fingerprint(path):
    path = path.resolve(strict=True)
    st = path.stat()
    if not path.is_file() or st.st_size == 0:
        raise ValueError(f"Missing or empty file: {path}")
    return {"path": str(path), "bytes": st.st_size, "mtime_ns": st.st_mtime_ns,
            "device": st.st_dev, "inode": st.st_ino}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("record", "check"))
    p.add_argument("index", type=Path)
    p.add_argument("first", type=Path)
    p.add_argument("second", type=Path)
    p.add_argument("ef_build", type=int)
    p.add_argument("r", type=int)
    p.add_argument("--update-method", choices=("active", "deg", "deg_freshdiskann"), default="active")
    p.add_argument("--angle", type=int, default=10)
    args = p.parse_args()
    active = args.update_method == "active"
    record = {"schema_version": 2, "index": fingerprint(args.index),
              "inputs": [fingerprint(args.first), fingerprint(args.second)],
              "parameters": {"ef_build": args.ef_build, "r": args.r,
                             "pruneopt": int(active), "angle": args.angle if active else None,
                             "first_max_distance": 1, "second_max_distance": 1}}
    path = Path(str(args.index) + ".inputs.json")
    if args.action == "check":
        if json.loads(path.read_text()) != record:
            raise ValueError("Index inputs, file metadata, or construction settings have changed")
    else:
        temporary = Path(str(path) + ".part")
        temporary.write_text(json.dumps(record, indent=2) + "\n")
        temporary.replace(path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"Index check failed: {exc}. Use a fresh RUN_DIR or index path; existing files were not modified.")
