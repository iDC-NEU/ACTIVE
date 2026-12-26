# CL threshold sensitivity

The experiment tests all 15 pairs with `CL_1 <= CL_2`. Each pair starts from the same full ACTIVE index and runs ten deletion rounds. Each round removes 1% of the original base.

| CL_2 | CL_1 values |
| --- | --- |
| 0 | 0 |
| 1/3 | 0, 1/3 |
| 1/2 | 0, 1/3, 1/2 |
| 2/3 | 0, 1/3, 1/2, 2/3 |
| 1 | 0, 1/3, 1/2, 2/3, 1 |

## Run

Place the four vectors in `datasets/OpenImage/` or pass another directory as the first argument. Run from the repository root.

```bash
bash scripts/exp/parameter_CL/run.sh
```

The runner prepares the workload and builds the index if needed. It calls `scripts/operations/delete.sh` with `EF_BUILD=200`, `EF_UPDATE=100`, `R=40`, `THREADS=32`, `L=100`, `K=10` and `ANGLE=10` by default.

Set `PREPARED_DIR`, `RUN_DIR`, `FULL_INDEX` or `LOG_DIR` to change paths. If prepared files fail validation, the runner tries a sibling directory ending in `.parameter-cl`. Use `--dry-run` to preview commands.

## Results

The run directory under `scripts/log/` contains a separate `delete.log` for each pair and ten tables from `round_01.csv` to `round_10.csv`. Each table lists `cl_1`, `cl_2`, deletions per second (`delete_ops`) and post-update recall (`recall_after`).

Rebuild the tables from the logs with

```bash
python3 scripts/exp/parameter_CL/summarize.py /path/to/run-logs
```
