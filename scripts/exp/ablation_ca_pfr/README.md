# CA-PFR ablation

Four repair strategies start from the same full ACTIVE index. Each removes 1% of the original base per round for 90 rounds.

| Variant | `CA_PFR_VARIANTS` key | CL_1 | CL_2 |
| --- | --- | --- | --- |
| Mild | `mild` | 1 | 1 |
| +Moderate | `moderate` | 1/3 | 1 |
| +Severe | `severe` | 1/3 | 1/2 |
| Mild+Severe | `mild_severe` | 1/3 | 1/3 |

## Run

Place the four vector files in `datasets/OpenImage/` or pass another directory as the first argument. From the repository root, run

```bash
bash scripts/exp/ablation_ca_pfr/run.sh
```

The runner checks or generates query weights, 90 deletion traces and 91 ground truth files in `DATASET_DIR/prepared_ca_pfr/`. State 0 covers the full base. The runner builds the index once if needed.

Defaults are `EF_BUILD=200`, `EF_UPDATE=100`, `R=40`, `THREADS=32`, `L=100`, `K=10` and a 10° angle. Use `--dry-run` to preview the commands. To compare two variants, run

```bash
CA_PFR_VARIANTS="mild severe" bash scripts/exp/ablation_ca_pfr/run.sh
```

## Results

The default run directory is under `scripts/log/`. Set `PREPARED_DIR`, `RUN_DIR`, `FULL_INDEX` or `LOG_DIR` to change paths.

- `summary.csv` reports total deletions divided by timed deletion seconds and Recall@10 after round 90.
- `per_round.csv` gives deletion OPS and post-update Recall@10 by round.

Incomplete runs retain their logs, exit codes and completed-round counts. Missing values stay blank. Regenerate the tables with the command below. For a subset, append `--variants` followed by the selected keys.

```bash
python3 scripts/exp/ablation_ca_pfr/summarize.py /path/to/logs
```
