# Deletion comparison

DEG (RBR), DEG_FreshDiskANN (NRBR) and ACTIVE each load the same ACTIVE index over the full base. Each method runs ten rounds. A batch contains 1% of the full base, rounded down.

| Setting | Value |
| --- | --- |
| Construction EF / update EF | 200 / 100 |
| Threads / maximum degree | 32 / 40 |
| Angle | 10° |
| Search L / K | 100 / 10 |

## Run

Place the four image and text vector files in `datasets/OpenImage/`. If the workload is missing, prepare it once from the repository root.

```bash
python3 scripts/data_tools/prepare.py datasets/OpenImage --long-term-rounds 0
```

The benchmark checks the prepared files and builds the initial index if missing.

```bash
bash scripts/exp/main_for_delete/run.sh
```

The default modalities are `img/text`. For Caselaw, prepare and run with `text/loc`.

```bash
python3 scripts/data_tools/prepare.py datasets/caselaw/data/prepared \
  --modality1 text --modality2 loc --long-term-rounds 0
bash scripts/exp/main_for_delete/run.sh datasets/caselaw/data/prepared \
  --modality1 text --modality2 loc
```

Pass another dataset directory as the first argument. Use the same modality order
as preparation.

## Results

Logs and tables go to `scripts/log/<dataset-key>/<timestamp>-<pid>/`.

- `per_round.csv` records operations per second, post-update Recall@10 and distance evaluations across both modalities. The count is the last field of each `delete cmp counts` line.
- `summary.csv` reports total operations divided by total update time, mean and final recall, and total and mean distance counts.

To rebuild both tables, replace `/path/to/logs` with the run directory containing `deg.log`, `deg_freshdiskann.log` and `active.log`.

```bash
python3 scripts/exp/main_for_delete/summarize.py /path/to/logs
```
