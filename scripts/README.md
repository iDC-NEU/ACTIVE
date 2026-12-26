# Run the full pipeline

From the repository root, run the sample or supply a directory with two base files and two query files.

```bash
bash scripts/run_pipeline.sh datasets/oi_mini
bash scripts/run_pipeline.sh datasets/caselaw/data/prepared \
  --modality1 text --modality2 loc
```

The pipeline prepares data, compiles ACTIVE, builds or reuses indexes, then runs static search, deletion and insertion. Add `--dry-run` to preview the commands.

## Inputs

Choose two different modalities from `img`, `text` and `loc`. Each needs a `base_<modality>_emb.fvecs` and a `query_<modality>_emb.fvecs` file. The score is `alpha * L2(first) + (1 - alpha) * L2(second)`.

## Method

The pipeline runs ACTIVE construction, search, deletion and insertion.
It prepares static, insertion and deletion inputs.
For DEG (RBR) and DEG_FreshDiskANN (NRBR), see [Supported Update Methods](operations/README.md#supported-update-methods).

ACTIVE deletion requires `0 <= CL_1 <= CL_2 <= 1`. Internally, `delta_i = 1 - cl_i`.

```bash
bash scripts/run_pipeline.sh datasets/oi_mini \
  --cl-1 0.3333333333333333 --cl-2 0.5
```

## Settings

Command-line options override environment variables.

| Variable | Description |
| --- | --- |
| `CL_1=0.3333333333333333` | First CL threshold for ACTIVE deletion. Override with `--cl-1`. |
| `CL_2=0.5` | Second CL threshold for ACTIVE deletion. Override with `--cl-2`. |
| `ANGLE=10` | ACTIVE construction and update angle in degrees. Set `--angle` to 10, 15, 20, 30, 40, 50, 60, 70, 80 or 90. |
| `MODALITY1=img`, `MODALITY2=text` | First and second modality types. `--modality1` and `--modality2` override these environment variables. |
| `DATASET_DIR` | Dataset directory. Default `datasets/oi_mini`. |
| `THREADS=32`, `K=10` | Worker threads and number of nearest neighbors. |
| `ROUNDS=10`, `UPDATE_RATE=0.01` | Update rounds and fraction of the full base per round. |
| `SEED=42`, `ALPHA_MIN=0`, `ALPHA_MAX=1` | Alpha random seed and sampling range. |
| `PREPARED_DIR` | Prepared data directory. Default `DATASET_DIR/prepared`. |
| `RUN_DIR`, `LOG_DIR` | Index/build and log directories. See [operations/README.md](operations/README.md). |

Each batch contains `int(base_count * float(update_rate))` objects and must include at least one. The pipeline verifies the preparation manifest and file hashes before reuse.

Use a new `PREPARED_DIR` when changing the input order or preparation settings. Use a new `RUN_DIR` when changing vectors or construction settings. See [operations](operations/README.md) for output paths.


## Benchmarks

| Experiment | Guide |
| --- | --- |
| Deletion | [Main deletion benchmark](exp/main_for_delete/README.md) |
| Insertion | [Main insertion benchmark](exp/main_for_insert/README.md) |
| Long-term updates | [Sliding updates](exp/long_term_update/README.md) |
| Concurrent updates | [Read-write workload](exp/mixed_workload/README.md) |
| CL sensitivity | [CL thresholds](exp/parameter_CL/README.md) |
| Angle sensitivity | [Pruning angle](exp/parameter_angle/README.md) |
| CA-PFR ablation | [Repair thresholds](exp/ablation_ca_pfr/README.md) |
| ACAR ablation | [First-layer pruning](exp/ablation_acar/README.md) |
