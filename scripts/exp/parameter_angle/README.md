# Pruning angle sensitivity

ACTIVE builds both indexes at 10°. Only the update angle varies. Deletions start from the full base and insertions from the first half. All angles share the same weights, traces and ground truth.

| Setting | Value |
| --- | --- |
| Method | ACTIVE |
| Index construction angle | 10 degrees |
| Update angles | 10, 30, 50, 70 and 90 degrees |
| Rounds | 5 per angle and operation |
| Batch size | 1% of the full base, rounded down |
| EF_BUILD | 200 |
| EF_UPDATE | 100 for deletion, 200 for insertion |
| R, L, K, THREADS | 40, 100, 10, 32 |
| CL_1, CL_2 | 1/3, 1/2 for deletion |

## Run

Put the four vectors in `datasets/OpenImage/` or pass another directory as the first argument. Run all five angles from the repository root.

```bash
bash scripts/exp/parameter_angle/run.sh
```

For a shorter run, choose a subset.

```bash
ANGLE_VALUES="10 30" bash scripts/exp/parameter_angle/run.sh
```

The runner prepares missing inputs and checks indexes against the construction angle. Use `--dry-run` to preview commands. Set `PREPARED_DIR`, `RUN_DIR` or `LOG_DIR` to change locations.

## Results

The run directory under `scripts/log/` contains `angle_<angle>/delete.log` and `angle_<angle>/insert.log`. Each table from `round_01.csv` to `round_05.csv` gives one row per angle with deletion and insertion OPS and post-update recall.

Rebuild tables for the two-angle example with

```bash
python3 scripts/exp/parameter_angle/summarize.py /path/to/logs --angles 10 30
```
