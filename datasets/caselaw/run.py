#!/usr/bin/env python3
"""Download and prepare aligned CaseLaw text/loc vectors (Python 3.8+)."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TAG = "fullname_unique_enhanced"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=["download", "prepare", "verify", "all"])
    p.add_argument("--raw-dir", type=Path, default=HERE / "data/raw")
    p.add_argument("--output-dir", type=Path, default=HERE / "data/prepared")
    p.add_argument("--dry-run", action="store_true", help="只打印命令，不下载或写入数据")
    a = p.parse_args()
    raw, out = a.raw_dir.resolve(), a.output_dir.resolve()
    metadata = out / "metadata"

    def call(name, *args):
        interpreter = "bash" if name.endswith(".sh") else sys.executable
        cmd = [interpreter, str(HERE / "scripts" / name), *map(str, args)]
        print("+ " + shlex.join(cmd), flush=True)
        if not a.dry_run:
            subprocess.run(cmd, check=True)

    if a.step in ("all", "prepare") and not a.dry_run:
        if out.exists() and any(out.iterdir()):
            p.error("输出目录非空，请指定新目录；中断后也请使用新目录重新预处理")
    if a.step in ("all", "download"):
        call("download_caselaw.sh", raw)
    if a.step in ("all", "prepare"):
        call("extract_resolvable_single_text_fvecs.py", "--root", raw, "--output-dir", metadata)
        call("encode_aligned_court_coordinates_from_csv.py", "--root", raw,
             "--output-dir", metadata, "--coordinate-csv",
             HERE / "resources/court_coordinates.csv", "--output-tag", TAG)
        call("verify_aligned_court_coordinates_fvecs.py", "--output-dir", metadata, "--geo-tag", TAG)
    if a.step in ("all", "prepare") and not a.dry_run:
        # Move vector files within the output filesystem.
        files = {}
        relocated = {}
        for split in ("base", "query"):
            for kind, target in (
                ("text", f"caselaw_{split}_text_resolvable.fvecs"),
                ("loc", f"caselaw_{split}_geo_{TAG}.fvecs"),
            ):
                name = f"{split}_{kind}_emb.fvecs"
                (metadata / target).rename(out / name)
                files[name] = {"dimension": 1536 if kind == "text" else 2}
                relocated[str(metadata / target)] = str(out / name)
        # Update manifest paths after moving the vector files.
        def update_paths(value):
            if isinstance(value, dict):
                return {k: update_paths(v) for k, v in value.items()}
            if isinstance(value, list):
                return [update_paths(v) for v in value]
            return relocated.get(value, value) if isinstance(value, str) else value
        for path in metadata.glob("*.json"):
            path.write_text(json.dumps(update_paths(json.loads(path.read_text())), indent=2) + "\n")
        coordinate = HERE / "resources/court_coordinates.csv"
        manifest = {"raw_dir": str(raw), "files": files,
                    "selection": "count == 1 and eligible_location; exclude_national=False; no overrides",
                    "coordinate_csv_sha256": hashlib.sha256(coordinate.read_bytes()).hexdigest()}
        (metadata / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if a.step in ("all", "prepare", "verify"):
        call("verify_dataset.py", "--output-dir", out)
    if a.step in ("all", "prepare") and not a.dry_run:
        print(f"完成：{out}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError, ValueError) as e:
        sys.exit(f"执行失败：{e}")
