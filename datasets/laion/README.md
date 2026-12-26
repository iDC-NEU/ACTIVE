# LAION vectors

The paper uses 10,642,155 image–text pairs from LAION-400M. The scripts prepare a base of this size and 1,000 separate query pairs.

## Requirements

Use Python 3.8+, NumPy and aria2. Allow hundreds of GB for the source shards and about 44 GB for the four output files.

```bash
sudo apt update
sudo apt install build-essential cmake python3 python3-pip python3-venv \
  libboost-all-dev libtbb-dev ca-certificates aria2
```

From the repository root, create an environment named `active` and install NumPy.

```bash
python3 -m venv active
source active/bin/activate
python -m pip install numpy
```

If `active/` already exists, run `source active/bin/activate` to reuse it.


## Quick start

Run from the repository root. Preview the paired shard URLs, download them,
then prepare the vectors. Downloads support resuming.

```bash
python3 datasets/laion/download.py --dry-run
python3 datasets/laion/download.py
python3 datasets/laion/sample.py \
  --base-count 10642155 --query-count 1000 --seed 42
bash scripts/run_pipeline.sh datasets/laion/data/prepared
```

To store the source files elsewhere, use the same `--raw-dir` for both steps. Choose a new output directory each time you run `sample.py`.

```bash
python3 datasets/laion/download.py --raw-dir /path/to/laion_raw
python3 datasets/laion/sample.py \
  --raw-dir /path/to/laion_raw --output-dir /path/to/laion_vectors
```

## Input data

The [LAION embedding directory](https://deploy.laion.ai/8f83b608504d46bb81708ec86e912220/embeddings/) contains two sets of NumPy arrays.

| Directory | Files | Contents |
| --- | --- | --- |
| `img_emb/` | `img_emb_<shard>.npy` | Precomputed 512-dimensional image vectors. |
| `text_emb/` | `text_emb_<shard>.npy` | Precomputed 512-dimensional text vectors. |

Image and text arrays must have matching shard IDs, row counts and 512 floating-point values per row. The downloader records progress in `data/raw/download_manifest.json`. Sampling checks the manifest for missing shards. For manual downloads, supply both complete sets.

## Output data

The sampler reads memory-mapped arrays in batches of 4,096 rows by default. Change this with `--batch-size`. It uses the same shard and row IDs for both modalities and writes each pair to one split. Rows follow source order.

| File | Default Rows | Dimensions |
| --- | --- | --- |
| `base_img_emb.fvecs` | 10,642,155 | 512 |
| `base_text_emb.fvecs` | 10,642,155 | 512 |
| `query_img_emb.fvecs` | 1,000 | 512 |
| `query_text_emb.fvecs` | 1,000 | 512 |

Each record contains a little-endian `int32` dimension and 512 `float32` values without extra normalization. The output files have no global header.

`metadata/base_original_ids.u64` and `metadata/query_original_ids.u64` store little-endian row IDs across shards in numeric order. Use the offsets in `sampling_manifest.json` to recover the original rows.

The final command runs ACTIVE on the four vectors. It writes query weights,
static ground truth and insertion/deletion workloads to
`data/prepared/prepared/`. 

## Directory Structure

```text
laion/
├── download.py              # Discover and download paired embedding shards
├── sample.py                # Paired subset preparation and fvecs export
├── data/                    # Generated data excluded from Git
│   ├── raw/
│   │   ├── img_emb/
│   │   └── text_emb/
│   └── prepared/
│       ├── base_img_emb.fvecs
│       ├── base_text_emb.fvecs
│       ├── query_img_emb.fvecs
│       ├── query_text_emb.fvecs
│       └── metadata/
└── README.md
```
