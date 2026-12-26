# Concurrent reads and updates

This benchmark measures query latency while a sliding window changes. Each round removes the oldest 1% of the full base and adds the next 1%. Readers search the most recently published graph.

## Run

Place the four vectors in `datasets/OpenImage/` or pass another dataset directory. Run from the repository root.

```bash
bash scripts/exp/mixed_workload/run.sh datasets/OpenImage
```

The runner shares [input checks and preparation](../long_term_update/README.md) with the long-term experiment. It builds or reuses one ACTIVE index on the first half of the base. Each method starts from this index. Use `--update-method` to select `active`, `deg` or `deg_freshdiskann`. The default runs all three.

## Settings

By default 16 threads update the graph and 16 issue queries. Each reader selects one query at random and waits 1 ms after it finishes. The delay falls outside the latency measurement.

| Setting | Default |
| --- | --- |
| `MIXED_ROUNDS` | 10 |
| `THREADS` | 32 |
| `QUERY_SEED` | 20260725 |
| `QUERY_DELAY_MS` | 1 |
| `EF_BUILD`, `EF_UPDATE` | 200 |
| `R`, `L`, `K`, `ANGLE` | 40, 100, 10, 10 |

Use `PREPARED_DIR`, `RUN_DIR`, `INDEX_PATH` and `LOG_DIR` to choose data, index and log locations.

## Results

Each method writes `mixed_workload.log` and `query_timeline.csv` under `LOG_DIR/<method>/`. Each row gives nearest-rank P50, P95 and P99 latency in milliseconds for queries that finished in the same one-second window.

The last concurrent window may be shorter. Empty windows have blank values. The `final` row measures one second of queries after updates finish.

When preparation is needed, the runner generates at least 50 sliding rounds.
It runs only the requested number of rounds and reuses sufficient existing data.
