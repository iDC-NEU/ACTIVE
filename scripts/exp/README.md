# Experiments

The deletion and insertion comparisons in the paper use all five datasets.
The remaining experiments use the full OpenImage (OI) dataset with 507,444
base objects and 1,000 queries.

| Experiment | Datasets | Guide |
| --- | --- | --- |
| Deletion comparison | OpenImage, Howto100M, CC3M, LAION and Caselaw | [Run and results](main_for_delete/README.md) |
| Insertion comparison | OpenImage, Howto100M, CC3M, LAION and Caselaw | [Run and results](main_for_insert/README.md) |
| Long-term updates | Full OpenImage (OI) | [Run and results](long_term_update/README.md) |
| Concurrent reads and updates | Full OpenImage (OI) | [Run and results](mixed_workload/README.md) |
| Parameter sensitivity (CL) | Full OpenImage (OI) | [Run and results](parameter_CL/README.md) |
| Parameter sensitivity (Angle) | Full OpenImage (OI) | [Run and results](parameter_angle/README.md) |
| Ablation study (CA-PFR) | Full OpenImage (OI) | [Run and results](ablation_ca_pfr/README.md) |
| Ablation study (ACAR) | Full OpenImage (OI) | [Run and results](ablation_acar/README.md) |

The scripts default to `datasets/OpenImage/`. The deletion and insertion
runners accept a dataset directory and modality options, including Caselaw
with `--modality1 text --modality2 loc`. Each guide describes the
inputs, parameters and outputs. Dataset download links and preparation
instructions are listed in the [project README](../../README.md#datasets).
