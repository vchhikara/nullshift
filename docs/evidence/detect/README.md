# Detection evidence (M3, 2026-12-03)

Label: measured on the synthetic twin. No claim about real data.

Files: `dev-report.json` (development split, used for choices), `test-report.json` (test split days 575-729, 5 dev seeds, run after `freeze.json`), `hidden-A.json`, `hidden-B.json`, `hidden-10k.json` (hidden configs, test split, each run once; seeds are not in the reports). Command: `uv run python scripts/eval_detect.py <split> <out> [seeds | hidden:A|B|10k]`.

## Method
- Unit: one batch-day. Normal day = no label. Fault day = any ML fault label (gradual episodes cover every day of the episode). Legit, repair and integrity days are separate classes.
- Thresholds: quantile of scores on clean calibration days (365-514). The model fits on days 0-364.
- Complete policy (`policy`) = combined rule OR a new blocking violation from `ingest/integrity.py` today.
- Combined rule = max of calibrated tail scores of bank, Isolation Forest and designation rate. Chosen on development days only.
- Integrity faults (family 7) are not in the ML counts. The 5 mock fault names each stop the seal in `tests/sim/test_twin_e2e.py`.

## Results, complete policy (hold budget set on calibration days, realized rate on normal days)
| Set | Normal days | Budget | Realized false holds | Fault-day recall |
|---|---|---|---|---|
| Test, 5 dev seeds | 284 | 0.5 / 1 / 2 / 5 % | 5 / 5 / 7 / 16 | 236 / 250 / 272 / 298 of 358 |
| Hidden A (3 configs) | 182 | 1 % | 2 (CP 0.1-3.9 %) | 135 of 194 |
| Hidden B (3 configs) | 156 | 1 % | 2 (CP 0.2-4.6 %) | 170 of 242 |
| Hidden 10k | 47 | 1 % | 1 | 58 of 85 |

- The realized false-hold rate is above the budget (test: 5 of 284 is 1.8 % at the 1 % budget). Clean calibration days have thinner tails than development and test days. The 1 % target is not met with certainty. The Clopper-Pearson interval of the test run includes 1 %.
- Day-level recall 95 % needs a normal hold rate near 18-19 % on the test split (`normal_hold_rate_at_recall`). Day-level recall is limited by early days of gradual episodes. Episode-level recall (any day of the episode held) is 7 of 7 gradual episodes on the test split.
- Per-family recall, severity bins, delay, Clopper-Pearson intervals, blocked bootstrap and rivals (count, rate, seasonal, designation, bank, iforest, cusum) are in the JSON files.
- Legitimate changes with a matching plan: 3 of 8 held on test (plan digest matched 14 of 24 plans on days 0-574; no match means the batch stays held). Legit without evidence: 6 of 7 held (correct). Repair days held: 80 of 93 (review burden).
- CUSUM alone has a high false-hold rate (carry-over from fault days). It is not in the combined rule.
- Normal days: hidden 182 + 156 + 47 = 385, under the section 9 target of 500. The test split of the dev seeds (284 normal days) is not a fresh holdout. SHORTFALL: more hidden seeds and a new freeze are needed. Effective count after blocked bootstrap: test 263-313 at the 1 % and 5 % budgets. Hidden values are in `blocked_bootstrap` of `hidden-*.json`.
- Hidden episodes per family (all groups): mapping_change 27, gradual 28, graph_corruption 26, privileged_exposure 33, bulk_designation 29, mass_status 34, correlated_org 22 (under the target of 25).
- Integrity (family 7) recall is INFERRED, not measured. One instance per mock fault name stops the seal (`test_twin_e2e.py`). Test split labels hold 41 integrity instances (duplicate_row 9, reorder 7, duplicate_conflict 8, replay_part 10, missing_part 7) that never ran through the mock HR. Hidden integrity labels were not counted (20 integrity-only days).
- `normal_hold_rate_at_recall` is descriptive. Its threshold comes from the outcomes, so it is not an operating point.
- The Isolation Forest seed is set in the evaluator, outside the freeze. First test run (per-seed forests, file not kept): 258 of 358 fault days, 6 false holds at the 1 % budget. Committed run (seed 0, also used for hidden): 250 of 358, 5 false holds.

## Limits
- Same author drew and evaluated the hidden seeds. correlated_org has 22 hidden episodes (target 25).
- Matched pairs look alike by design. Only plan digests separate them, and 10 of 24 plans did not match any candidate grouping.
- No legitimate twin for mass status, graph corruption, acquisition.
