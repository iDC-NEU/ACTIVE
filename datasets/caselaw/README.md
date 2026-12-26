# Caselaw vectors

Download Caselaw embeddings and metadata, then export paired text and
court-location vectors. Documents with one text vector and a resolvable court
location are retained in their original base or query split.

## Requirements

Use Linux, Bash, Python 3.8+ and aria2. The Python scripts use the standard library.

```bash
sudo apt update
sudo apt install build-essential cmake python3 python3-pip python3-venv \
  libboost-all-dev libtbb-dev ca-certificates aria2
```

## Quick start

Run from the repository root. The first command previews the steps. The second
downloads, prepares and verifies the vectors. Downloads support resuming, and
vector preparation requires an empty or new output directory.

```bash
python3 datasets/caselaw/run.py all --dry-run  # Preview commands
python3 datasets/caselaw/run.py all            # Download, prepare, and verify
```

To run individual stages, use

```bash
python3 datasets/caselaw/run.py download
python3 datasets/caselaw/run.py prepare
python3 datasets/caselaw/run.py verify
```

For files stored outside the repository, supply both paths.

```bash
python3 datasets/caselaw/run.py prepare \
  --raw-dir /path/to/caselaw_raw \
  --output-dir /path/to/caselaw_vectors
```

Run ACTIVE on the resulting vectors with

```bash
bash scripts/run_pipeline.sh datasets/caselaw/data/prepared \
  --modality1 text --modality2 loc
```

The pipeline uses the four vectors as input and writes query weights, static
ground truth and insertion/deletion workloads to `data/prepared/prepared/`.
Set `PREPARED_DIR` to change that location.

## Input data

The downloader saves the following four files in `datasets/caselaw/data/raw/`.

| File | Contents |
| --- | --- |
| [`caselaw_base_embeddings.bin`](https://comp21storage.z5.web.core.windows.net/caselaw/caselaw_base_embeddings.bin) | Precomputed base text embeddings. |
| [`caselaw_query_embeddings.bin`](https://comp21storage.z5.web.core.windows.net/caselaw/caselaw_query_embeddings.bin) | Precomputed query text embeddings. |
| [`caselaw_base_metadata.jsonl`](https://comp21storage.z5.web.core.windows.net/caselaw/caselaw_base_metadata.jsonl) | Base court names and jurisdictions. |
| [`caselaw_query_metadata.jsonl`](https://comp21storage.z5.web.core.windows.net/caselaw/caselaw_query_metadata.jsonl) | Query court names and jurisdictions. |

The bundled `resources/court_coordinates.csv` maps courts to projected, scaled coordinates. Deterministic offsets distinguish some courts at the same location.

## Output data

The four files in `datasets/caselaw/data/prepared/` use little-endian records. Each record starts with an `int32` dimension followed by that many `float32` values.

| File | Dimensions | Contents |
| --- | --- | --- |
| `base_text_emb.fvecs` | 1,536 | Base text vectors. |
| `query_text_emb.fvecs` | 1,536 | Query text vectors. |
| `base_loc_emb.fvecs` | 2 | Base court-location vectors. |
| `query_loc_emb.fvecs` | 2 | Query court-location vectors. |

`metadata/` contains document ID mappings, manifests and verification reports.

## Directory Structure

```text
caselaw/
├── run.py                    # Download, prepare, and verify entry point
├── scripts/                  # Extraction, encoding, and verification scripts
├── resources/
│   └── court_coordinates.csv # Court-name-to-coordinate mapping
├── data/                     # Generated data excluded from Git
│   ├── raw/
│   └── prepared/
│       ├── base_text_emb.fvecs
│       ├── query_text_emb.fvecs
│       ├── base_loc_emb.fvecs
│       ├── query_loc_emb.fvecs
│       └── metadata/
└── README.md
```
