# Detector hybrid gate (Phase 0, 2026-12-06)

Label: measured on the synthetic twin. Diagnostic only. No frozen file changed. Phase 1 (ADR-0018, refreeze) is skipped because the gate failed.

Harness: `scripts/diag_bakeoff.py` (now also runs the current detector). 13 tuning configs, evaluation days 515-729, 1,309 fault days, 1,017 normal days. Each config fits on its own clean days, sets its threshold at the 99th percentile of its clean calibration-day scores (1 % budget), and scores days 515+. The current detector is the `bank` combined score (`score_raw`, `combine`, `COMBINED`) from `src/nullshift/detect/bank.py`, calibrated the same way. Raw scores come from `eval_retune.run` (stream mode).

Candidates: (a) a Gaussian mixture tail score (3 components, diagonal) as one more member of the max rule, same shape as K2; (a') the same with MCD as the member; (b) a budget split, 0.5 % mixture plus 0.5 % MCD, hold if either fires; (b2) 0.5 % current detector plus 0.5 % mixture.

Pass rule: recall above the baseline, no more normal false holds, no family loses more than 5 points.

## Result A: per-config calibration threshold (the specified harness)

| Detector | Fault days | Normal false holds | bulk | corr | grad | graph | integ | mapp | mass | priv |
|---|---|---|---|---|---|---|---|---|---|---|
| Baseline, current bank | 957 (73 %) | 25 | 99 | 100 | 61 | 73 | 60 | 91 | 95 | 100 |
| (a) bank + mixture member | 988 (75 %) | 31 | 99 | 99 | 61 | 99 | 64 | 96 | 95 | 100 |
| (a') bank + MCD member | 965 (73 %) | 26 | 99 | 100 | 63 | 72 | 60 | 90 | 94 | 100 |
| (b) mixture 0.5 % + MCD 0.5 % | 946 (72 %) | 17 | 97 | 98 | 57 | 98 | 58 | 95 | 91 | 98 |
| (b2) bank 0.5 % + mixture 0.5 % | 983 (75 %) | 30 | 98 | 100 | 60 | 100 | 63 | 95 | 95 | 100 |

Per-family numbers are percent of fault days. Verdict: (a) FAIL (6 more false holds). (a') FAIL (1 more false hold). (b) FAIL (recall below baseline: 946 < 957, and mass status loses 4 points, bulk 2). (b2) FAIL (5 more false holds).

Note: with a threshold set on only about 150 clean calibration days per config, the baseline itself shows 25 of 1,017 (2.5 %) false holds. The 1 % budget is not met by any row. The shipped detector pools thresholds and reaches 880 of 1,309 at 10 false holds (retune report).

## Result B: equal false holds (oracle, not deployable)

The threshold is set so every detector has the same normal false holds on the evaluation days (13 of 1,017). This isolates score quality.

| Detector | Fault days | False holds | bulk | corr | grad | graph | integ | mapp | mass | priv |
|---|---|---|---|---|---|---|---|---|---|---|
| Baseline, current bank | 880 (67 %) | 13 | 95 | 99 | 54 | 68 | 54 | 89 | 94 | 95 |
| (a) bank + mixture member | 887 (67 %) | 13 | 89 | 99 | 53 | 99 | 57 | 93 | 84 | 93 |
| (a') bank + MCD member | 883 (67 %) | 13 | 97 | 99 | 54 | 67 | 54 | 89 | 90 | 97 |
| mixture alone | 769 (58 %) | 13 | 78 | 84 | 46 | 98 | 48 | 82 | 72 | 74 |
| MCD alone | 932 (71 %) | 13 | 98 | 99 | 62 | 57 | 58 | 89 | 87 | 96 |
| union of MCD and mixture | 829 (63 %) | 13 | 84 | 85 | 51 | 98 | 50 | 86 | 72 | 77 |

(a) gains 7 fault days (+0.5 point) but loses 10 points on mass status (94 to 84), a fail of the family rule. It does lift graph corruption from 68 % to 99 %.

## Conclusion

The gate FAILS. No hybrid beats the baseline with equal or fewer false holds and no family loss above 5 points. Phase 1 is not run. The mixture member fixes graph corruption (73 to 99 % in Result A) at the cost of false holds and mass-status recall. MCD alone has the best recall at equal false holds (932) but it loses graph corruption (57 %). The 95 % day-level target is out of reach on this twin. All numbers come from the synthetic twin.

Evidence: `docs/evidence/detect/diag-hybrid-gate-calibration-threshold.json`, `docs/evidence/detect/diag-hybrid-gate-equal-false-holds.json`. Reproduce: `uv run --with pyod python scripts/diag_bakeoff.py <out.json> [oracle]` (needs `var/diag_feats.pkl`, built on first run; the current-detector scores are cached in `var/diag_bank.pkl`).
