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
| Test, 5 dev seeds | 284 | 0.5 / 1 / 2 / 5 % | 5 / 5 / 7 / 16 | 225 / 250 / 272 / 298 of 358 |
| Hidden A (3 configs) | 182 | 1 % | 2 (CP 0.1-3.9 %) | 135 of 194 |
| Hidden B (3 configs) | 156 | 1 % | 2 (CP 0.2-4.6 %) | 170 of 242 |
| Hidden 10k | 47 | 1 % | 1 | 58 of 85 |

- The realized false-hold rate is above the budget (test: 5 of 284 is 1.8 % at the 1 % budget). Clean calibration days have thinner tails than development and test days. The 1 % target is not met with certainty. The Clopper-Pearson interval of the test run includes 1 %.
- Day-level recall 95 % needs a normal hold rate near 18-19 % on the test split (`normal_hold_rate_at_recall`). Day-level recall is limited by early days of gradual episodes. Episode-level recall (any day of the episode held) is 7 of 7 gradual episodes on the test split.
- Per-family recall, severity bins, delay, Clopper-Pearson intervals, blocked bootstrap and rivals (count, rate, seasonal, designation, bank, iforest, cusum) are in the JSON files.
- Legitimate changes with a matching plan: 3 of 8 held on test (plan digest matched 14 of 24 plans on days 0-574; no match means the batch stays held). Legit without evidence: 6 of 7 held (correct). Repair days held: 79 of 93 at the 1 % budget (review burden).
- CUSUM alone has a high false-hold rate (carry-over from fault days). It is not in the combined rule.
- Normal days: hidden 182 + 156 + 47 = 385, under the section 9 target of 500. The test split of the dev seeds (284 normal days) is not a fresh holdout. SHORTFALL at M3 time, closed by the second draw below (754 fresh normal days). Effective count after blocked bootstrap: test 263-313 at the 1 % and 5 % budgets. Hidden values are in `blocked_bootstrap` of `hidden-*.json`.
- Hidden episodes per family (all groups): mapping_change 27, gradual 28, graph_corruption 26, privileged_exposure 33, bulk_designation 29, mass_status 34, correlated_org 22 (under the target of 25 at M3 time. The second draw has 100).
- Integrity (family 7) recall was INFERRED at M3 time, now measured (section below). One instance per mock fault name stops the seal (`test_twin_e2e.py`). Test split labels hold 41 integrity instances (duplicate_row 9, reorder 7, duplicate_conflict 8, replay_part 10, missing_part 7) that never ran through the mock HR. Hidden integrity labels were not counted (20 integrity-only days).
- `normal_hold_rate_at_recall` is descriptive. Its threshold comes from the outcomes, so it is not an operating point.
- The Isolation Forest seed is set in the evaluator, outside the freeze. First test run (per-seed forests, file not kept): 258 of 358 fault days, 6 false holds at the 1 % budget. Committed run (seed 0, also used for hidden): 250 of 358, 5 false holds.

## Limits
- Same author drew and evaluated the hidden seeds. correlated_org has 22 hidden episodes (target 25).
- Matched pairs look alike by design. Only plan digests separate them, and 10 of 24 plans did not match any candidate grouping.
- No legitimate twin for mass status, graph corruption, acquisition.

## Second hidden draw (2026-12-03, M3 corrections)
Label: measured on the synthetic twin. Decision in PLAN.md (2026-12-03 "M3 corrections"). Same author drew and evaluated the seeds, so the fingerprints prove no change after outcomes and do not blind anyone.

- Draw: 14 configs (7 variant A, 7 variant B, 1000 people, 64-bit seeds). Seeds in `var/hidden/seeds-2.json` (0600, git-ignored, sha256 `2cb64361d797b2fcec2f84ab2bd95a69192ba2756edf63e908e51f81d1672395`). Digests in `docs/evidence/freeze/fingerprints.json` (`second_draw`). First draw files unchanged. Label counts taken before any detector score: `hidden2-counts.json`. Commit a63923b holds the decision, draw and counts, made before the run.
- Run: `uv run python scripts/eval_detect.py test docs/evidence/detect/hidden2-all.json hidden2:all`. One run over all 14 configs, calibration days pooled, forest seed 0, detector hash equal to `freeze.json` (a722806e...). The old A, B and 10k groups were not run again.
- Reporting bug, found after the first run: episode recall keyed episodes by id only, and ids repeat across configs (11 correlated_org episodes instead of 100). I keyed by (config, id) and ran the same command once more. `hidden2-all-run1.json` is the first output. All day-level fields, thresholds and class counts are identical in both files (checked by script). Only `episode_recall` differs. Evaluator blob hashes: first run a61315d1..., final `42254107f3d037beba8712a84f5e6ffcc4e55fa9` (`scripts/eval_detect.py` is outside the freeze). This is a second execution of one configuration, disclosed here. No threshold or detector file changed between them.

### Correction to the older episode numbers
The episode key bug (episodes keyed by id only, ids repeat across configs) also hit every older run. Episode counts and episode recall in `test-report.json`, `hidden-A.json`, `hidden-B.json`, `hidden-10k.json` and `dev-report.json` are undercounted, and so are the M3 text lines on hidden episodes per family ("correlated_org 22", "7 of 7 gradual episodes"). A label-only count found 18 correlated_org episodes in just 3 of the old A configs, so the M3 shortfall of 22 against 25 was partly a counting error. Day-level numbers are not affected. The old groups were not run again and their files are not edited.

### Sample sizes reached (test split days 575-729)
Normal days 754 (target 500). Fault days 1039. Episodes: bulk_designation 118, correlated_org 100 (target 25), gradual 85, graph_corruption 117, mapping_change 105, mass_status 109, privileged_exposure 121. Gradual episodes are 85 in the evaluator and 79 by label id. Repair days 271, legitimate with plan 28, legitimate without plan 19, integrity-only days 59.

### Results, complete policy (hold budget set on calibration days)
| Budget | False holds on normal days (95 % CP) | Fault-day recall (95 % CP) |
|---|---|---|
| 0.5 % | 3 of 754 (0.08-1.16 %) | 676 of 1039 (62.1-68.0 %) |
| 1 % | 4 of 754 = 0.53 % (0.14-1.35 %) | 696 of 1039 = 67.0 % (64.0-69.8 %) |
| 2 % | 12 of 754 = 1.6 % (0.82-2.76 %) | 754 of 1039 = 72.6 % (69.7-75.3 %) |
| 5 % | 42 of 754 = 5.6 % (4.04-7.46 %) | 893 of 1039 = 86.0 % (83.7-88.0 %) |

- Headline (1 % budget): realized 0.53 %, upper 95 % bound 1.35 %. This run does not show a rate of 1 % or less with 95 % confidence (same wording as the M3 test run: not met with certainty). Blocked bootstrap 95 % interval 0.13-1.13 %, effective n 700.
- Day recall by family at 1 %: bulk_designation 111/118, correlated_org 98/100 (CP 93.0-99.8 %), privileged_exposure 107/121, mass_status 88/109, mapping_change 95/105, graph_corruption 117/117, gradual 332/629 (early days of gradual episodes are the miss). Episode recall: gradual 85 of 85, others equal to day recall (single-day episodes).
- The 95 % point recall target for the complete policy is NOT met at a 1 % budget (67.0 %). At 5 % it is 86.0 %. Day-level 95 % needs a normal hold rate of 24.4 % on this set (descriptive, tuned on outcomes).
- Legitimate with plan: 9 of 28 held. Legitimate without plan: 13 of 19 held. Repair days held: 205 of 271 (review burden).
- The earlier test split (284 normal days, 5 dev seeds) showed 1.8 % realized false holds at the 1 % budget. This fresh set shows 0.53 %. No claim beyond these two sets.

### Integrity recall (family 7): MEASURED on mock faults
`tests/sim/test_integrity_measured.py` feeds every labelled integrity instance (the day's observed rows, the fault named in the label) to the separate mock HR process and the seal. A no-fault control seals. Dev seeds (test split): 41 of 41 stop the seal (reorder 7, duplicate_row 9, duplicate_conflict 8, replay_part 10, missing_part 7; test passes). Hidden second draw (`NS_MEASURE_HIDDEN2=<file>`, output `integrity-hidden2.json`): 112 of 112 stopped (reorder 32, missing_part 25, replay_part 21, duplicate_row 17, duplicate_conflict 17). Clopper-Pearson 95 % lower bound 96.8 %.
Limit: the outcome depends mostly on the fault kind, not on the row content, so the 112 instances are not 112 independent trials. The real evidence covers 5 fault kinds on twin rows. Real HR faults outside these 5 kinds are not covered.
