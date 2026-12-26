# Build, Search and Update

Run the commands below from the repository root after [preparing the data](../data_tools/README.md). The default dataset is `datasets/oi_mini`.

## Supported Update Methods

ACTIVE includes both update baselines evaluated in the paper. Use `--update-method` to select the index construction and update strategies. The default is `active`.

| Method | `--update-method` | Index construction | Deletion | Insertion |
| --- | --- | --- | --- | --- |
| ACTIVE | `active` | ACTIVE | CA-PFR | ACTIVE |
| DEG (RBR) | `deg` | DEG | RBR | DEG |
| DEG_FreshDiskANN (NRBR) | `deg_freshdiskann` | DEG | NRBR | DEG |

Both DEG variants use the same index construction and incremental insertion algorithms. They differ in how they repair the graph after deletions.

Each command runs index construction, static search, deletion, insertion and result summarization for one method.

```bash
# ACTIVE
bash scripts/operations/run_all.sh datasets/oi_mini --update-method active

# DEG (RBR)
bash scripts/operations/run_all.sh datasets/oi_mini --update-method deg

# DEG_FreshDiskANN (NRBR)
bash scripts/operations/run_all.sh datasets/oi_mini --update-method deg_freshdiskann
```

For the update baseline comparisons in the paper, all methods within each experiment start from the same ACTIVE index.

## Individual Stages

```bash
bash scripts/operations/build.sh    # Build or reuse full-base and insertion indexes
bash scripts/operations/search.sh   # Static search
bash scripts/operations/delete.sh   # Deletion and evaluation
bash scripts/operations/insert.sh   # Insertion and evaluation
```

Use the same modalities, method and construction angle for each stage. Add `--dry-run` to preview commands.

The following example builds DEG indexes and evaluates NRBR deletion and DEG insertion.

```bash
bash scripts/operations/build.sh --update-method deg_freshdiskann
bash scripts/operations/delete.sh --update-method deg_freshdiskann
bash scripts/operations/insert.sh --update-method deg_freshdiskann
```

## Index Reuse

Each index has an `.inputs.json` file. Reuse requires matching input paths, sizes, timestamps, file identities and construction settings. The check uses metadata. If it fails, choose a fresh `RUN_DIR` to preserve the old index.

Paths under `datasets/` retain their relative directories. External datasets use `external/<name>-<path-hash>`. Nondefault modalities and methods add suffixes to the default paths.

## Results

`run_all.sh` writes `search.csv` with recall and latency in ms per query. The files `delete.csv` and `insert.csv` report throughput and recall before and after each round. The run also produces `summary.txt` and `summary.json`.

Rebuild the reports from saved logs with

```bash
python3 scripts/operations/summarize.py /path/to/logs
```

## Executables

`build_index`, `insert` and `update` accept a trailing `--update-method`. The builder also accepts `--angle` and defaults to 10°. Both DEG methods ignore the construction angle. For ACTIVE deletion, `update` accepts `--cl-1` and `--cl-2` in either order, with `0 <= CL_1 <= CL_2 <= 1`.

## Settings

| Variable | Description |
| --- | --- |
| `CL_1=0.3333333333333333` | First CL threshold for ACTIVE deletion. Override with `--cl-1`. |
| `CL_2=0.5` | Second CL threshold for ACTIVE deletion. Override with `--cl-2`. |
| `UPDATE_METHOD=active` | See [Supported Update Methods](#supported-update-methods). The `--update-method` option overrides this variable. |
| `MODALITY1=img`, `MODALITY2=text` | First and second modalities (`img`, `text`, or `loc`). Alternatively pass `--modality1` and `--modality2` to any stage. |
| `DATASET_DIR` | Default `datasets/oi_mini`. |
| `PREPARED_DIR` | Default `DATASET_DIR/prepared`. |
| `EF_BUILD=200`, `EF_UPDATE=100` | Construction and update candidate pool sizes. |
| `R=40` | Maximum neighbors per node. |
| `THREADS=32` | Worker threads. |
| `ANGLE=10` | ACTIVE construction and update angle in degrees. Set `--angle` to 10, 15, 20, 30, 40, 50, 60, 70, 80 or 90. |
| `K=10` | Nearest neighbors returned. |
| `L=100` | Search candidate pool during updates. |
| `ROUNDS=10` | Update rounds. |
| `STATIC_L=200` | Static search L limit. |
| `SEARCH_TYPE=0` | Sweep from K to the static search L limit. Set to 1 for fixed L. |
| `RUN_DIR` | Default `scripts/operations/artifacts/oi_mini` for indexes and new build outputs. |
| `LOG_DIR` | Default `scripts/log/oi_mini/<timestamp>-<pid>` for logs and summaries. |
| `BUILD_JOBS=$THREADS` | Compilation parallelism. |
| `AUTO_BUILD=1` | Set to 0 to use existing binaries. |
