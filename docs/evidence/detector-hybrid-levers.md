# Hybrid detector: two threshold levers (2026-12-06)

Label: measured on the synthetic twin, diagnostic only. Same harness and data as `detector-hybrid-gate.md` (13 tuning configs, 1,309 fault days, 1,017 normal days). No frozen file changed. No refreeze. Reproduce: `uv run --with pyod python scripts/diag_bakeoff.py levers <out.json>`. Raw numbers: `docs/evidence/detect/diag-hybrid-levers.json`.

## Lever (a): threshold method for the current detector

Pass rule: at most 10 of 1,017 normal false holds with a deployable threshold. The conformal rule (i) was dropped from the candidate list by the owner side. Its row is shown for reference only.

| Threshold | Fault days | False holds | graph | mass | mapping |
|---|---|---|---|---|---|
| Per-config 99th percentile (baseline) | 957 (73%) | 25 | 73 | 95 | 91 |
| Pooled 99th percentile over configs | 935 (71%) | 17 | 71 | 95 | 91 |
| (ii) shrunk, 0.5 x per-config 99th + 0.5 x pooled 99th | 954 (72%) | 24 | 72 | 95 | 91 |
| (ii) shrunk, w 0.25, same | 954 (72%) | 24 | 72 | 95 | 91 |
| Highest calibration score (per-config, pooled, or any shrink of the two) | 885 (67%) | 10 | 67 | 93 | 87 |

Result: shrinking toward the pooled 99th percentile keeps 24 false holds. Only a highest-score threshold reaches 10 false holds. It costs 72 fault days against the baseline (957 to 885, 5.5 points). All three highest-score variants give the same row, because the pooled highest score is at or above every config's own highest score. A shrink of two such values therefore equals the pooled highest. A one-sided pass: 10 of 1,017 is reached, at that recall cost.

Live thresholds: the shipped live rule is in `src/nullshift/training/artifact.py` `_calibrate` (`np.quantile(..., method="higher")` per budget). That file is outside the frozen set (`detect/*`, `impact/*`, `twin/policy.py`; list in `docs/evidence/detect/freeze.json`), so a change there needs no refreeze of the detector hash. `artifact.py` line 151 checks that a refit reproduces the pinned thresholds, so a threshold change invalidates the pinned reproduction of every stored artifact. Each stored model must be refit and re-registered. This file was not edited (another worktree owns it).

## Lever (b): strict separate threshold for the mixture

First number: graph corruption days with a mixture score above the config's highest clean calibration mixture score: 138 of 140 (98.6%). That is above the 90% bar, so the candidate was tested.

The mixture alone at its calibration maximum: 785 (59%) fault days at 14 false holds. That alone breaks the cap of 10 (1%).

| Candidate (bank threshold, mixture rule) | Fault days | False holds | graph | mass | mapping |
|---|---|---|---|---|---|
| Bank at pooled highest only (reference, 10 false holds) | 885 (67%) | 10 | 67 | 93 | 87 |
| Bank pooled highest OR mixture above its calibration maximum | 953 (72%) | 20 | 99 | 93 | 93 |
| Same, mixture above 1.25 x its calibration range | 946 (72%) | 14 | 99 | 93 | 92 |
| Same, mixture above 2 x, 3 x or 10 x its range | 941 / 941 / 939 | 13 | 98 / 98 / 97 | 93 | 91 |
| Bank per-config 99th OR mixture above its maximum | 1,005 (76%) | 32 | 100 | 96 | 95 |

Pass rule: no family loses more than 5 points, and at most 1% false holds (10 of 1,017). The family rule holds against both references (no family loses 5 points). The cap fails in every row: the lowest is 13 false holds, and it does not fall below 13 when the mixture threshold rises to 10 x its calibration range. Three normal days carry extreme mixture scores that no threshold removes. Verdict: FAIL on the cap by 3 false holds. Recall at 13 false holds is 941 of 1,309 (71.9%), 56 days above the 885 reference at 10 false holds, almost all on graph corruption (67% to 98%).

## Decision

No candidate passes both rules, so no protocol, ADR-0018 draft or fresh-draw commitment was written. The 95% day-level target is out of reach on this twin. All numbers come from the synthetic twin.
