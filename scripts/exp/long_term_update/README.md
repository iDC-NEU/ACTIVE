# Long-term updates

Each round removes the oldest batch and inserts the next batch before measuring Recall@K. The window holds half the full base, rounded down. By default, each batch contains 1% of the full base.

## Run

Put the four vector files in `datasets/OpenImage/` or pass another directory. Run from the repository root.

```bash
bash scripts/exp/long_term_update/run.sh datasets/OpenImage
```

The default run compares `active`, `deg` and `deg_freshdiskann` over 50 rounds. Each method reloads the same ACTIVE index. For a two-round DEG run, use

```bash
LONG_TERM_ROUNDS=2 bash scripts/exp/long_term_update/run.sh \
  datasets/OpenImage --update-method deg
```

`LONG_TERM_ROUNDS` overrides `ROUNDS`. The [operation settings](../../operations/README.md) also apply. Use `--dry-run` to preview the steps.

## Data and index reuse

The runner checks the manifest, query weights, initial base, traces and ground truth. It generates missing inputs with `prepare.py`. If the preparation directory contains incompatible files, it tries a sibling ending in `.long-term`, then a fresh directory under `LOG_DIR`.

The default index is `insert_initial.index` under `RUN_DIR`. If its metadata differs from the base or construction settings, the runner builds a separate index. An explicit `INDEX_PATH` must be unused or contain a matching ACTIVE index.

`ALPHA_PATH` and `SLIDING_DIR` can point to existing external inputs.
The sliding directory can contain `traces/round_00_trace.bin` and
`gt/round_00.ivecs`, or use `trace/` and
`gt/round_00/top10_results.ivecs`. A run of N rounds requires N traces and
N+1 GT files. GT 0 describes the initial window, and GT 1 follows trace 0.
A trace stores one little-endian int32 batch count, followed by ascending
deletion IDs and ascending insertion IDs. IDs are relative to the full base.

## Results

Each method writes `sliding.log` and `long_term.csv` under `LOG_DIR/<method>/`. The CSV records `round`, `update_ops` and post-update `recall`. Throughput counts both deletions and insertions and includes repair time. The log also records initial recall.

To rebuild the table, pass the log and the number of completed rounds.

```bash
python3 scripts/exp/long_term_update/summarize.py /path/to/sliding.log 50
```

When preparation is needed, the runner generates at least 50 sliding rounds.
It runs only the requested number of rounds and reuses sufficient existing data.
