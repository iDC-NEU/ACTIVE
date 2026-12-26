#!/usr/bin/env python3
"""Discover and download matching LAION image/text embedding shards."""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urljoin
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
SOURCE = "https://deploy.laion.ai/8f83b608504d46bb81708ec86e912220/embeddings/"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(value for key, value in attrs if key == "href" and value)


def discover(base, modality):
    url = urljoin(base.rstrip("/") + "/", modality + "_emb/")
    with urlopen(url, timeout=60) as response:
        parser = Links()
        parser.feed(response.read().decode("utf-8"))
    files = {}
    for link in parser.links:
        match = re.fullmatch(modality + r"_emb_(\d+)\.npy", link)
        if match:
            index = int(match[1])
            if index in files:
                raise ValueError(f"Duplicate shard: {index}")
            files[index] = urljoin(url, link)
    if not files:
        raise ValueError(f"No embedding shards found: {url}")
    return files


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw-dir", type=Path, default=HERE / "data/raw")
    p.add_argument("--base-url", default=SOURCE)
    p.add_argument("--dry-run", action="store_true", help="List URLs without downloading shards")
    args = p.parse_args()
    image = discover(args.base_url, "img")
    text = discover(args.base_url, "text")
    if image.keys() != text.keys():
        raise ValueError("Image/text shard IDs differ; refusing incomplete paired download")
    if not args.dry_run and not shutil.which("aria2c"):
        p.error("aria2c is required")
    manifest = args.raw_dir.resolve() / "download_manifest.json"
    plan = {"base_url": args.base_url, "shard_ids": sorted(image), "complete": False}
    if not args.dry_run:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps(plan, indent=2) + "\n")
    for index in sorted(image):
        for modality, urls in (("img", image), ("text", text)):
            print(urls[index], flush=True)
            if args.dry_run:
                continue
            directory = args.raw_dir.resolve() / (modality + "_emb")
            directory.mkdir(parents=True, exist_ok=True)
            subprocess.run([
                "aria2c", "--continue=true", "--auto-file-renaming=false",
                "--allow-overwrite=false", "--file-allocation=none",
                "--max-connection-per-server=4", "--split=4", "--max-tries=10",
                "--retry-wait=5", "--connect-timeout=30", "--timeout=60",
                f"--dir={directory}", f"--out={modality}_emb_{index}.npy", urls[index],
            ], check=True)
    if not args.dry_run:
        plan["complete"] = True
        manifest.write_text(json.dumps(plan, indent=2) + "\n")


if __name__ == "__main__":
    main()
