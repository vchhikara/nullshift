Per-tenant calibration (own clean calibration days) against pooled calibration (all configs). Detector `policy`, test split. Each seed is one tenant.

Budget 1%

| tenant | calibration | normal (false holds) | repair held | fault recall |
|---|---|---|---|---|
| seed 1001 | pooled | 1/58 | 14/18 | 53/70 |
| seed 1002 | pooled | 1/72 | 16/18 | 45/55 |
| seed 1003 | pooled | 0/47 | 13/17 | 55/83 |
| seed 1004 | pooled | 1/53 | 22/24 | 53/73 |
| seed 1005 | pooled | 2/54 | 14/16 | 44/77 |
| seed 1001 | own | 1/58 | 14/18 | 56/70 |
| seed 1002 | own | 1/72 | 16/18 | 44/55 |
| seed 1003 | own | 1/47 | 14/17 | 56/83 |
| seed 1004 | own | 1/53 | 22/24 | 59/73 |
| seed 1005 | own | 3/54 | 15/16 | 46/77 |
| all | pooled | 5/284 | 79/93 | 250/358 |
| all | own | 7/284 | 81/93 | 261/358 |

Budget 5%

| tenant | calibration | normal (false holds) | repair held | fault recall |
|---|---|---|---|---|
| seed 1001 | pooled | 3/58 | 15/18 | 62/70 |
| seed 1002 | pooled | 3/72 | 17/18 | 48/55 |
| seed 1003 | pooled | 2/47 | 13/17 | 69/83 |
| seed 1004 | pooled | 3/53 | 23/24 | 63/73 |
| seed 1005 | pooled | 5/54 | 15/16 | 56/77 |
| seed 1001 | own | 4/58 | 16/18 | 65/70 |
| seed 1002 | own | 5/72 | 17/18 | 48/55 |
| seed 1003 | own | 4/47 | 16/17 | 73/83 |
| seed 1004 | own | 2/53 | 22/24 | 61/73 |
| seed 1005 | own | 3/54 | 15/16 | 51/77 |
| all | pooled | 16/284 | 83/93 | 298/358 |
| all | own | 18/284 | 86/93 | 298/358 |


## Reading (written by hand after the run on 2026-12-05, 5 dev seeds, test split, 1 tenant per seed)

- Pooled calibration reproduces `test-report.json` (250 of 358 fault days and 5 of 284 false holds at 1 %, 298 and 16 at 5 %).
- Own calibration at 1 %: 261 of 358 fault days, 7 of 284 false holds, 81 of 93 repair days held. At 5 %: 298 of 358, 18 of 284, 86 of 93.
- So per-tenant calibration costs 0 to 2 more false holds in 284 normal days and changes fault recall by +11 (1 %) and 0 (5 %) days. The sample is small. These differences are inside the Clopper-Pearson intervals of `test-report.json`. They do not show a better or worse method.
- Limit: each tenant has about 150 calibration days (750 across five seeds), so own thresholds have more noise than pooled ones. The live system uses own calibration, so the "own" rows are the closer match to serving.
- Command: `uv run python scripts/eval_calibration.py --md docs/evidence/eval-calibration.md` (this section is added by hand, so a rerun overwrites it).
