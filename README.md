# ACTIVE

ACTIVE is a dynamic Pareto-frontier-based unified index for dual-vector
queries. It supports index construction, approximate nearest-neighbor search,
insertion, and deletion in a single index.

The paper and appendix are available on
[arXiv](https://arxiv.org/abs/2610.35751).

## Features

- Unified indexing and search for objects with two vector attributes.
- Dynamic insertion and deletion support.
- End-to-end scripts for data preparation, index construction, search, and update evaluation.

## Requirements

- Python 3.8 or later and Bash.
- A C++20-compatible compiler, CMake, Boost, TBB, and OpenMP.
- An x86 processor with AVX-512 and FMA support for the current distance
  implementation.

Install the system packages on Ubuntu or Debian.

```bash
sudo apt update
sudo apt install build-essential cmake python3 python3-pip python3-venv \
  libboost-all-dev libtbb-dev ca-certificates aria2
```

## Quick Start

We provide a script to run ACTIVE on the included `oi_mini` dataset and
introduce the workflow. This OpenImage sample contains 10,000 base vectors.

Clone the repository and run the script from its root directory.

```bash
git clone https://github.com/iDC-NEU/ACTIVE.git
cd ACTIVE
bash scripts/run_pipeline.sh datasets/oi_mini
```

The script runs **data preparation**, **index construction**, **static search**,
**deletion**, **insertion** and **log summarization** in sequence. It prepares query
weights, traces and exact ground truth, then builds or reuses a full-base
index and a half-base index for insertion. By default, deletion and insertion
each run for 10 rounds with a batch size of 1% of the full base.

Indexes and build files are stored in
`scripts/operations/artifacts/<dataset-key>/`. Logs and reports are stored in
`scripts/log/<dataset-key>/<timestamp>-<pid>/`. Dataset keys distinguish
input paths and modality pairs. Prepared data and indexes are checked
before reuse.

Results include `search.csv`, `delete.csv`, `insert.csv`, `summary.txt`
and `summary.json`. See the [pipeline guide](scripts/README.md) for options,
[data preparation](scripts/data_tools/README.md) for generated inputs, and
[operations](scripts/operations/README.md) for individual stages and reuse checks.

## Input Data

By default, each dataset directory must contain the following four files.

```text
base_img_emb.fvecs
base_text_emb.fvecs
query_img_emb.fvecs
query_text_emb.fvecs
```

Select different modalities with `--modality1` and `--modality2` (`img`, `text`,
or `loc`). The pipeline reads `base_<modality>_emb.fvecs` and
`query_<modality>_emb.fvecs` for each selected type. Alpha weights the first
modality. Defaults remain `img` and `text`.


## Configuration

The scripts are configured through environment variables. Common options are listed below.

| Variable | Default | Description |
| --- | --- | --- |
| `THREADS` | `32` | Number of worker threads. |
| `K` | `10` | Number of nearest neighbors to return. |
| `ROUNDS` | `10` | Number of insertion or deletion rounds. |
| `UPDATE_RATE` | `0.01` | Fraction of the full base updated per round. |
| `CL_1` | `1/3` | First CL threshold for ACTIVE deletion, also set by `--cl-1`. |
| `CL_2` | `1/2` | Second CL threshold for ACTIVE deletion, also set by `--cl-2`. |
| `UPDATE_METHOD` | `active` | Fixed to ACTIVE in this pipeline. |
| `EF_BUILD` | `200` | Candidate-pool size used during construction. |
| `EF_UPDATE` | `100` | Candidate-pool size used during updates. |
| `R` | `40` | Maximum number of neighbors per node. |
| `ANGLE` | `10` | ACTIVE construction and update angle in degrees. Set `--angle` to 10, 15, 20, 30, 40, 50, 60, 70, 80 or 90. |

## Experiments and Reproducibility

### Compared Methods

| Method | Description |
| --- | --- |
| DEG (RBR) | RBR for deletions and DEG’s incremental construction strategy for insertions. |
| DEG_FreshDiskANN (NRBR) | NRBR for deletions and DEG’s incremental construction strategy for insertions. |
| ACTIVE | CA-PFR + ACAR |

Deletion experiments compare all three methods. Insertion experiments compare DEG and ACTIVE, since DEG and DEG_FreshDiskANN share the same insertion procedure. Methods in each update experiment start from the same ACTIVE index.

ACTIVE integrates the update baselines listed above. See [Supported Update Methods](scripts/operations/README.md#supported-update-methods) for command-line options and usage examples. For multi-vector retrieval (MR), see DEG [1] and Wolverine [4].

### Datasets

We evaluate ACTIVE on five publicly available dual-vector datasets. Here, $D_x$ and $D_y$ are the dimensions of the two vector attributes. Each dataset has 1,000 query objects, except Caselaw, which has approximately 88,300.

The table lists the evaluation sizes reported in the paper.

| Dataset | $D_x$ | $D_y$ | Base objects | Contents |
| --- | --- | --- | --- | --- |
| OpenImage (OI) [1] | 768 | 768 | 507,444 | Text–Image |
| Howto100M (HM) [1] | 1,024 | 768 | 1,238,875 | Text–Video |
| CC3M (CM) [1] | 768 | 768 | 3,131,153 | Text–Image |
| LAION (LN) [2] | 512 | 512 | 10,642,155 | Text–Image |
| Caselaw (CW) [3] | 1,536 | 2 | 7,288,481 | Text–Coordinates |

OpenImage, Howto100M and CC3M are available on [Google Drive](https://drive.google.com/drive/folders/1K_IybJB1A94_8_ziF8rmVf4EtuMySbzr?usp=drive_link). Download and preparation instructions for LAION and Caselaw are provided in the [LAION guide](datasets/laion/README.md) and [Caselaw guide](datasets/caselaw/README.md), respectively. Each dataset contains four files, one base file and one query file for each modality.

### Reproducing the Experiments

See the [experiment overview](scripts/exp/README.md) for the dataset coverage and guides for all experiments. The scripts default to `datasets/OpenImage/`. Each guide lists the required inputs, parameters, run commands and output files.

| Experiment | Entry point | Guide |
| --- | --- | --- |
| Deletion comparison | `scripts/exp/main_for_delete/run.sh` | [README](scripts/exp/main_for_delete/README.md) |
| Insertion comparison | `scripts/exp/main_for_insert/run.sh` | [README](scripts/exp/main_for_insert/README.md) |
| Long-term updates | `scripts/exp/long_term_update/run.sh` | [README](scripts/exp/long_term_update/README.md) |
| Concurrent reads and updates | `scripts/exp/mixed_workload/run.sh` | [README](scripts/exp/mixed_workload/README.md) |
| Parameter sensitivity (CL) | `scripts/exp/parameter_CL/run.sh` | [README](scripts/exp/parameter_CL/README.md) |
| Parameter sensitivity (Angle) | `scripts/exp/parameter_angle/run.sh` | [README](scripts/exp/parameter_angle/README.md) |
| Ablation study (CA-PFR) | `scripts/exp/ablation_ca_pfr/run.sh` | [README](scripts/exp/ablation_ca_pfr/README.md) |
| Ablation study (ACAR) | `scripts/exp/ablation_acar/run.sh` | [README](scripts/exp/ablation_acar/README.md) |

## Project Structure

```text
ACTIVE/
├── include/                         # Index and component headers
├── src/                             # Library implementation
├── test/                            # Build, search and update executables
├── datasets/
│   ├── oi_mini/                     # OpenImage sample vectors
│   ├── caselaw/                     # Caselaw download and preparation
│   └── laion/                       # LAION download and preparation
├── scripts/
│   ├── data_tools/                  # Workload preparation and exact ground truth
│   ├── exp/
│   │   ├── main_for_delete/         # Deletion comparison
│   │   ├── main_for_insert/         # Insertion comparison
│   │   ├── long_term_update/        # Long-term updates
│   │   ├── mixed_workload/          # Concurrent reads and updates
│   │   ├── parameter_CL/            # Parameter sensitivity (CL)
│   │   ├── parameter_angle/         # Parameter sensitivity (Angle)
│   │   ├── ablation_ca_pfr/         # Ablation study (CA-PFR)
│   │   ├── ablation_acar/           # Ablation study (ACAR)
│   │   └── README.md                # Experiment overview and dataset coverage
│   ├── operations/                  # Build, search, update and summary scripts
│   ├── log/                         # Generated logs and summaries
│   ├── run_pipeline.sh              # ACTIVE pipeline on the sample dataset
│   └── README.md                    # Pipeline guide
├── CMakeLists.txt                   # Build configuration
└── README.md                        # Project documentation
```

## References

[1] Ziqi Yin, Jianyang Gao, Pasquale Balsebre, Gao Cong, and Cheng Long.
"DEG: Efficient Hybrid Vector Search Using the Dynamic Edge Navigation
Graph." *Proceedings of the ACM on Management of Data*, 3(1), Article 29,
2025. [https://doi.org/10.1145/3709679](https://doi.org/10.1145/3709679)

[2] LAION-400M precomputed image and text embeddings.
[Download directory](https://deploy.laion.ai/8f83b608504d46bb81708ec86e912220/embeddings/).

[3] Caselaw dataset preparation.
[https://github.com/harsha-simhadri/big-ann-benchmarks/blob/main/dataset_preparation/caselaw_dataset.md](https://github.com/harsha-simhadri/big-ann-benchmarks/blob/main/dataset_preparation/caselaw_dataset.md)

[4] Dawei Liu, Bolong Zheng, Ziyang Yue, Fuhao Ruan, Xiaofang Zhou, and Christian S. Jensen.
"Wolverine: Highly Efficient Monotonic Search Path Repair for Graph-Based ANN Index Updates."
*Proceedings of the VLDB Endowment*, 18(7), 2268–2280, March 2025.
[https://doi.org/10.14778/3734839.3734860](https://doi.org/10.14778/3734839.3734860)

## Citation

If you use ACTIVE in your research, please cite the
[ACTIVE paper](https://arxiv.org/abs/2610.35751).
