# Prepare experiment data

Run from the repository root with Python 3.8+ and a C++17 compiler. The script reads two base files and two query files. It ranks the full base once per query, then selects the top K live IDs for each state.

```bash
python3 scripts/data_tools/prepare.py datasets/OpenImage --long-term-rounds 0
python3 scripts/data_tools/prepare.py datasets/caselaw/data/prepared \
  --modality1 text --modality2 loc --long-term-rounds 0
```

## Options

| Option | Description |
| --- | --- |
| `--modality1 img`, `--modality2 text` | First and second input modalities. Choose two different types from `img`, `text`, and `loc`. Files follow `base_<modality>_emb.fvecs` and `query_<modality>_emb.fvecs`. Alpha weights the first modality. |
| `--output` | Output directory. Default `DATASET_DIR/prepared`. Must not exist. |
| `--k 10` | Number of nearest neighbors in each GT record. |
| `--threads N` | GT workers. Defaults to at most 8 CPU threads. |
| `--rounds 10`, `--update-rate 0.01` | Update rounds and fraction of the full base per round. |
| `--delete-only` | Prepare query weights and deletion inputs only. |
| `--long-term-rounds 50` | Sliding rounds. Set to 0 to skip the sliding base, traces and GT. |
| `--seed 42`, `--alpha-min 0`, `--alpha-max 1` | Alpha random seed and sampling range. |

Batch size is `int(base_count * float(update_rate))`. The result must be at least one. Each run requires a new output directory.

## Outputs

The commands above produce 20 traces and 23 ground truth files. Running
`prepare.py` without `--long-term-rounds 0` also prepares 50 sliding rounds,
for 70 traces and 74 ground truth files in total. All stages share `query_alpha.fvecs`, `query_alpha.txt` and `manifest.json`.

| Experiment | Traces | Ground truth |
| --- | --- | --- |
| Static | None | `static_gt.ivecs` |
| Insertion | 10 in `insert/traces/` | 11 in `insert/gt/` |
| Deletion | 10 in `delete/traces/` | 11 in `delete/gt/` |
| Sliding updates (when enabled) | 50 in `long_term/traces/` | 51 in `long_term/gt/` |

`base_for_insert/` contains the first half of both base files, rounded down.
`base_for_long_term/` contains independent copies of these files. Allow disk
space for another half of the full base. Both experiments use the same
`insert_initial.index` when the construction settings match.

Each sliding trace contains an int32 batch size B, then B deletion IDs and
B insertion IDs. Trace `round_00_trace.bin` changes the initial state
`round_00.ivecs` into `round_01.ivecs`. After r updates the live IDs are
in `[r * B, initial + r * B)`. The batch must be smaller than the window,
and the final upper bound must fit within the full base. Reduce
`--long-term-rounds` when increasing the update rate.

## Deletion only

The CA-PFR workload uses 90 deletion traces and 91 ground truth files, including the initial state.

```bash
python3 scripts/data_tools/prepare.py datasets/OpenImage \
  --delete-only --rounds 90 --long-term-rounds 0 --output datasets/OpenImage/prepared_ca_pfr
```
