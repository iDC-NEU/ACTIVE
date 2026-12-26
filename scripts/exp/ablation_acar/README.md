# ACAR ablation on OpenImage

ACTIVE applies a special pruning rule to the first skyline layer. The `nofl` variant uses angular pruning on every layer. Both compute distances directly and build on the full base with a 10° angle, EF 200, R 40 and 32 threads.

## Run

Place these files in `datasets/OpenImage/`.

```text
base_img_emb.fvecs
base_text_emb.fvecs
query_img_emb.fvecs
query_text_emb.fvecs
```

The experiment also needs `prepared/query_alpha.fvecs` and `prepared/static_gt.ivecs` under the dataset directory. If missing, prepare them once from the repository root.

```bash
python3 scripts/data_tools/prepare.py datasets/OpenImage --long-term-rounds 0
```

Run both variants with

```bash
bash scripts/exp/ablation_acar/run.sh
```

The runner checks both indexes before reuse. If a check fails, move the affected index and its `.inputs.json` file aside before rebuilding.

## Separate steps

```bash
bash scripts/exp/ablation_acar/build.sh
bash scripts/exp/ablation_acar/search.sh
```

Building writes `nofl.index` and `active.index` beside the scripts. Search runs `nofl` first, then ACTIVE, with identical queries and weights. K is 10 and L ranges from 10 to 200 in steps of 10.

## Results

Each run writes `search_nofl.log` and `search_active.log` under `scripts/log/OpenImage/<timestamp>-<pid>/`. New builds also produce `build_nofl.log` and `build_active.log`.

After both searches finish, the runner writes `search.csv` in the same directory.
Each row compares Recall@10 and mean latency in milliseconds per query at the same L.

| L | active_recall | active_latency_ms | active_nofl_recall | active_nofl_latency_ms |
| --- | --- | --- | --- | --- |
| 10 to 200 in steps of 10 | ACTIVE recall | ACTIVE latency | nofl recall | nofl latency |

To rebuild the CSV from saved logs, replace `/path/to/logs` with the directory
containing `search_active.log` and `search_nofl.log`.

```bash
python3 scripts/exp/ablation_acar/summarize.py /path/to/logs
```
