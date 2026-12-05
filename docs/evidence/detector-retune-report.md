# Detector retune report (2026-12-05)

Items F1, F2, F3, F4, F6. Stream S6. Label: measured on the synthetic twin. Hidden configs are **process-blinded** (see F6). No claim about real data. Protocol: `detector-retune-protocol.md` (committed first, one amendment before results).

## Result in short

- The protocol ran to the end. No target was reached. Fault-day recall of the complete policy at the 1 % budget on the hidden configs: 837 of 1,228 (68.2 %) before, 857 of 1,228 (69.8 %) after. The 95 % target is not met.
- Two of five candidates were kept (K2, K5). Three were dropped by the pre-registered rule (K1, K3, K4).
- Worse after the change: the live-mode false-hold rate on hidden configs (served score 15 of 892 before, 21 of 892 after; quiet-normal 1 of 92 before, 3 of 92 after), recall at the 5 % budget (hidden stream served score 1,013 before, 991 after), and recall at the 2 % budget on the tuning seeds (stream served score 972 before, 940 after).
- The false-hold rate in live mode (2.4 % on hidden normal days, 2.1 % on tuning) stays above the 1 % budget in both detector versions. The 95 % CP interval of the hidden live rate is 1.46 to 3.58 %.
- Two of 14 hidden configs could not run (twin generator defect `KeyError: 'D00'`). All hidden numbers cover 12 configs.

## Data and runs

| Set | Configs | Days used | Normal | Fault | Legit with plan | Legit without plan | Repair | Integrity |
|---|---|---|---|---|---|---|---|---|
| Tuning | seeds 1001-1005, 3001, 3002, 3003, 3005, 3006, 3007, 3008, 3009 (13) | 515-729 | 1,017 | 1,309 | 31 | 44 | 321 | 73 |
| Hidden | 14 derived from the committed secret, 12 ran | 515-729 | 892 | 1,228 | 37 | 38 | 315 | 70 |

Quiet-normal days: 149 on tuning, 92 on hidden (small, so the quiet-normal rate has wide intervals). Thresholds come from calibration days 365-514. Stream mode pools them over the configs. Live mode uses one threshold per config from the live-shaped model artifact.

## Candidate changes (tuning seeds, stream mode, served combined score, budget 1 %)

Baseline: 823 of 1,309 (62.9 %), normal false holds 18 of 1,017, quiet-normal 2 of 149 (1.34 %, so the false-hold budget for a candidate is 2 of 149).

| Candidate | Fault days | Change | Normal FH | Quiet FH | Decision and reason |
|---|---|---|---|---|---|
| K1 first and last weekday of month as contexts | 810 | -13 (-1.0 pt) | 11 | 1 | Dropped. Recall fell. |
| K2 `seasonal` joins `COMBINED` | 848 | +25 (+1.9 pt) | 15 | 2 | Kept. All rules hold (mass status 104 to 125, graph corruption 87 to 84, mapping 125 to 123). |
| K3 `n_fam_mis` and `n_pol_viol` join `BANK_FEATS` | 848 | 0 | 15 | 2 | Dropped. No gain. |
| K4 Isolation Forest with 500 trees | 853 | +5 (+0.4 pt) | 15 | 2 | Dropped. Below +1.0 pt. |
| K5 `bank` is the mean of the two largest tails | 880 | +32 (+2.4 pt) | 10 | 1 | Kept. Mass status 125 to 120 (-3.9 pt, inside the 5 pt limit). |

Evidence: `docs/evidence/detect/retune-tuning-baseline.json`, `retune-tuning-k1.json` to `retune-tuning-k5.json` (each run on top of the kept set before it; K1 and K3 and K4 files are the trial runs), `retune-tuning-final.json` (K2 + K5, stream and live). No candidate touched the gradual episodes directly: no window or CUSUM term may enter the hold score (ADR-0015 rule 6).

## Detector hashes

| | Hash |
|---|---|
| Before (`freeze.json` at commit 3e7a034) | `a722806eb62edb9678c4a70ed4009bc4036cab9d02dc3fc16f9c0242b6b665e7` |
| After (`freeze.json`, one refreeze, commit 5036ba2) | `c224a49bae4cfed4487dcc0a3c4c0324ccbdf579f8fc1a6670692f77236b60f7` |

Files changed: `src/nullshift/detect/bank.py` only (`COMBINED` gains `seasonal`, `score_raw` computes `bank` as the mean of the two largest tails). `impact/` and `twin/policy.py` are unchanged. The twin generator hash is unchanged.

## Measured numbers

All tables are produced by `uv run python scripts/retune_tables.py` from the JSON files. "Served score" is the combined score without the integrity rule (what `Loaded.hold` serves). "Complete policy" adds a new blocking integrity violation. Intervals are in the JSON files (`fault_days`, `day_recall`).


### tuning: classes {'normal': 1017, 'fault': 1309, 'legit_ev': 31, 'legit_noev': 44, 'repair': 321, 'integrity': 73}, blocked configs 0

| Mode | Metric (budget 1 %) | Before | After |
|---|---|---|---|
| stream, served score | fault-day recall (M1/M4) | 823/1309 (62.9%) | 880/1309 (67.2%) |
| stream, served score | gradual day recall | 400/802 (49.9%) | 438/802 (54.6%) |
| stream, served score | gradual episode recall | 104/108, median delay 1.0 | 106/108, median delay 1.0 |
| stream, served score | mass status day recall (M3) | 104/129 (80.6%) | 120/129 (93.0%) |
| stream, served score | legit with plan held (M5) | 10/31 (32.3%) | 9/31 (29.0%) |
| stream, served score | legit without plan held (M5) | 32/44 (72.7%) | 33/44 (75.0%) |
| stream, served score | repair days held (M5) | 245/321 (76.3%) | 255/321 (79.4%) |
| stream, served score | normal false holds (M6) | 18/1017 (1.8%) | 10/1017 (1.0%) |
| stream, served score | quiet-normal false holds (M6) | 2/149 (1.3%) | 1/149 (0.7%) |
| stream, complete policy | fault-day recall (M1/M4) | 876/1309 (66.9%) | 931/1309 (71.1%) |
| stream, complete policy | gradual day recall | 412/802 (51.4%) | 451/802 (56.2%) |
| stream, complete policy | gradual episode recall | 105/108, median delay 1.0 | 106/108, median delay 1.0 |
| stream, complete policy | mass status day recall (M3) | 105/129 (81.4%) | 120/129 (93.0%) |
| stream, complete policy | legit with plan held (M5) | 10/31 (32.3%) | 9/31 (29.0%) |
| stream, complete policy | legit without plan held (M5) | 32/44 (72.7%) | 33/44 (75.0%) |
| stream, complete policy | repair days held (M5) | 245/321 (76.3%) | 255/321 (79.4%) |
| stream, complete policy | normal false holds (M6) | 20/1017 (2.0%) | 12/1017 (1.2%) |
| stream, complete policy | quiet-normal false holds (M6) | 2/149 (1.3%) | 1/149 (0.7%) |
| live, served score | fault-day recall (M1/M4) | 942/1309 (72.0%) | 933/1309 (71.3%) |
| live, served score | gradual day recall | 471/802 (58.7%) | 476/802 (59.4%) |
| live, served score | gradual episode recall | 107/108, median delay 1.0 | 106/108, median delay 1.0 |
| live, served score | mass status day recall (M3) | 121/129 (93.8%) | 122/129 (94.6%) |
| live, served score | legit with plan held (M5) | 12/31 (38.7%) | 12/31 (38.7%) |
| live, served score | legit without plan held (M5) | 34/44 (77.3%) | 36/44 (81.8%) |
| live, served score | repair days held (M5) | 266/321 (82.9%) | 267/321 (83.2%) |
| live, served score | normal false holds (M6) | 34/1017 (3.3%) | 21/1017 (2.1%) |
| live, served score | quiet-normal false holds (M6) | 5/149 (3.4%) | 3/149 (2.0%) |
| live, complete policy | fault-day recall (M1/M4) | 969/1309 (74.0%) | 972/1309 (74.3%) |
| live, complete policy | gradual day recall | 478/802 (59.6%) | 488/802 (60.8%) |
| live, complete policy | gradual episode recall | 107/108, median delay 1.0 | 107/108, median delay 1.0 |
| live, complete policy | mass status day recall (M3) | 121/129 (93.8%) | 122/129 (94.6%) |
| live, complete policy | legit with plan held (M5) | 12/31 (38.7%) | 12/31 (38.7%) |
| live, complete policy | legit without plan held (M5) | 34/44 (77.3%) | 36/44 (81.8%) |
| live, complete policy | repair days held (M5) | 266/321 (82.9%) | 267/321 (83.2%) |
| live, complete policy | normal false holds (M6) | 35/1017 (3.4%) | 22/1017 (2.2%) |
| live, complete policy | quiet-normal false holds (M6) | 5/149 (3.4%) | 3/149 (2.0%) |

Fault-day recall by budget (served score / complete policy), stream mode and live mode:

| Budget | stream served before | after | stream policy before | after | live served before | after | live policy before | after |
|---|---|---|---|---|---|---|---|---|
| 0.005 | 768/1309 (58.7%) | 810/1309 (61.9%) | 838/1309 (64.0%) | 872/1309 (66.6%) | 878/1309 (67.1%) | 906/1309 (69.2%) | 917/1309 (70.1%) | 948/1309 (72.4%) |
| 0.01 | 823/1309 (62.9%) | 880/1309 (67.2%) | 876/1309 (66.9%) | 931/1309 (71.1%) | 942/1309 (72.0%) | 933/1309 (71.3%) | 969/1309 (74.0%) | 972/1309 (74.3%) |
| 0.02 | 972/1309 (74.3%) | 940/1309 (71.8%) | 991/1309 (75.7%) | 977/1309 (74.6%) | 979/1309 (74.8%) | 980/1309 (74.9%) | 1004/1309 (76.7%) | 1011/1309 (77.2%) |
| 0.05 | 1124/1309 (85.9%) | 1081/1309 (82.6%) | 1129/1309 (86.2%) | 1102/1309 (84.2%) | 1129/1309 (86.2%) | 1116/1309 (85.3%) | 1133/1309 (86.6%) | 1134/1309 (86.6%) |

Day recall by family, stream complete policy (before, after):

| Family | Before | After |
|---|---|---|
| gradual | 412/802 (51.4%) | 451/802 (56.2%) |
| mass_status | 105/129 (81.4%) | 120/129 (93.0%) |
| mapping_change | 125/145 (86.2%) | 130/145 (89.7%) |
| graph_corruption | 140/140 (100.0%) | 140/140 (100.0%) |
| privileged_exposure | 137/140 (97.9%) | 136/140 (97.1%) |
| bulk_designation | 132/136 (97.1%) | 134/136 (98.5%) |
| correlated_org | 104/104 (100.0%) | 104/104 (100.0%) |

Normal hold rate needed for 95 % recall, stream policy (descriptive): before 0.193, after 0.201

### hidden: classes {'normal': 892, 'fault': 1228, 'legit_ev': 37, 'legit_noev': 38, 'repair': 315, 'integrity': 70}, blocked configs 2

| Mode | Metric (budget 1 %) | Before | After |
|---|---|---|---|
| stream, served score | fault-day recall (M1/M4) | 762/1228 (62.1%) | 794/1228 (64.7%) |
| stream, served score | gradual day recall | 325/685 (47.4%) | 340/685 (49.6%) |
| stream, served score | gradual episode recall | 84/88, median delay 1.0 | 84/88, median delay 1.0 |
| stream, served score | mass status day recall (M3) | 97/121 (80.2%) | 108/121 (89.3%) |
| stream, served score | legit with plan held (M5) | 12/37 (32.4%) | 13/37 (35.1%) |
| stream, served score | legit without plan held (M5) | 28/38 (73.7%) | 27/38 (71.1%) |
| stream, served score | repair days held (M5) | 241/315 (76.5%) | 246/315 (78.1%) |
| stream, served score | normal false holds (M6) | 10/892 (1.1%) | 10/892 (1.1%) |
| stream, served score | quiet-normal false holds (M6) | 0/92 (0.0%) | 0/92 (0.0%) |
| stream, complete policy | fault-day recall (M1/M4) | 837/1228 (68.2%) | 857/1228 (69.8%) |
| stream, complete policy | gradual day recall | 340/685 (49.6%) | 349/685 (50.9%) |
| stream, complete policy | gradual episode recall | 85/88, median delay 1.0 | 85/88, median delay 1.0 |
| stream, complete policy | mass status day recall (M3) | 98/121 (81.0%) | 108/121 (89.3%) |
| stream, complete policy | legit with plan held (M5) | 12/37 (32.4%) | 13/37 (35.1%) |
| stream, complete policy | legit without plan held (M5) | 28/38 (73.7%) | 27/38 (71.1%) |
| stream, complete policy | repair days held (M5) | 241/315 (76.5%) | 246/315 (78.1%) |
| stream, complete policy | normal false holds (M6) | 11/892 (1.2%) | 11/892 (1.2%) |
| stream, complete policy | quiet-normal false holds (M6) | 0/92 (0.0%) | 0/92 (0.0%) |
| live, served score | fault-day recall (M1/M4) | 846/1228 (68.9%) | 873/1228 (71.1%) |
| live, served score | gradual day recall | 373/685 (54.5%) | 392/685 (57.2%) |
| live, served score | gradual episode recall | 85/88, median delay 1.0 | 85/88, median delay 1.0 |
| live, served score | mass status day recall (M3) | 105/121 (86.8%) | 112/121 (92.6%) |
| live, served score | legit with plan held (M5) | 15/37 (40.5%) | 15/37 (40.5%) |
| live, served score | legit without plan held (M5) | 30/38 (78.9%) | 30/38 (78.9%) |
| live, served score | repair days held (M5) | 255/315 (81.0%) | 256/315 (81.3%) |
| live, served score | normal false holds (M6) | 15/892 (1.7%) | 21/892 (2.4%) |
| live, served score | quiet-normal false holds (M6) | 1/92 (1.1%) | 3/92 (3.3%) |
| live, complete policy | fault-day recall (M1/M4) | 890/1228 (72.5%) | 917/1228 (74.7%) |
| live, complete policy | gradual day recall | 380/685 (55.5%) | 400/685 (58.4%) |
| live, complete policy | gradual episode recall | 85/88, median delay 1.0 | 86/88, median delay 1.0 |
| live, complete policy | mass status day recall (M3) | 106/121 (87.6%) | 112/121 (92.6%) |
| live, complete policy | legit with plan held (M5) | 15/37 (40.5%) | 15/37 (40.5%) |
| live, complete policy | legit without plan held (M5) | 30/38 (78.9%) | 30/38 (78.9%) |
| live, complete policy | repair days held (M5) | 255/315 (81.0%) | 256/315 (81.3%) |
| live, complete policy | normal false holds (M6) | 16/892 (1.8%) | 22/892 (2.5%) |
| live, complete policy | quiet-normal false holds (M6) | 1/92 (1.1%) | 3/92 (3.3%) |

Fault-day recall by budget (served score / complete policy), stream mode and live mode:

| Budget | stream served before | after | stream policy before | after | live served before | after | live policy before | after |
|---|---|---|---|---|---|---|---|---|
| 0.005 | 730/1228 (59.4%) | 752/1228 (61.2%) | 810/1228 (66.0%) | 820/1228 (66.8%) | 802/1228 (65.3%) | 813/1228 (66.2%) | 858/1228 (69.9%) | 868/1228 (70.7%) |
| 0.01 | 762/1228 (62.1%) | 794/1228 (64.7%) | 837/1228 (68.2%) | 857/1228 (69.8%) | 846/1228 (68.9%) | 873/1228 (71.1%) | 890/1228 (72.5%) | 917/1228 (74.7%) |
| 0.02 | 819/1228 (66.7%) | 848/1228 (69.1%) | 877/1228 (71.4%) | 897/1228 (73.0%) | 891/1228 (72.6%) | 891/1228 (72.6%) | 927/1228 (75.5%) | 930/1228 (75.7%) |
| 0.05 | 1013/1228 (82.5%) | 991/1228 (80.7%) | 1018/1228 (82.9%) | 1018/1228 (82.9%) | 1021/1228 (83.1%) | 1002/1228 (81.6%) | 1037/1228 (84.4%) | 1025/1228 (83.5%) |

Day recall by family, stream complete policy (before, after):

| Family | Before | After |
|---|---|---|
| gradual | 340/685 (49.6%) | 349/685 (50.9%) |
| mass_status | 98/121 (81.0%) | 108/121 (89.3%) |
| mapping_change | 114/134 (85.1%) | 115/134 (85.8%) |
| graph_corruption | 133/133 (100.0%) | 133/133 (100.0%) |
| privileged_exposure | 130/139 (93.5%) | 131/139 (94.2%) |
| bulk_designation | 142/144 (98.6%) | 142/144 (98.6%) |
| correlated_org | 123/127 (96.9%) | 125/127 (98.4%) |

Normal hold rate needed for 95 % recall, stream policy (descriptive): before 0.254, after 0.253

## F6: commit-reveal seed

- Commitment: `docs/evidence/hidden-seed-commitment.txt` (SHA-256 `054426debd90f841b7ae1fd5b9d665430e17879c9fb465c0cfe8dc4b7bb1b49f`, 2026-12-05T16:02:59Z), committed in 856489e before any evaluation run of this stream. The secret is `var/secrets/hidden_seed_s6.secret` (mode 0600, git-ignored).
- Reveal: `scripts/hidden_seed_reveal.py` checked the secret against the hash and derived 14 configs. Output saved in `docs/evidence/hidden-seed-revealed.txt`. The evaluator calls the same function and refuses a mismatch.
- Order: protocol, commitment, evaluator, tuning, refreeze, reveal, hidden runs. No change followed the reveal.
- Label: **process-blinded**. The seeds did not exist before the commitment, so no choice could depend on them. The residual: the same operator holds the secret and runs the evaluation. A second person who generates the secret would remove it. Not done.
- The secret file sits in the shared `var/secrets` folder of the main checkout (symlink). Any session of the owner can read it.

## Commands

```
uv run python scripts/hidden_seed_commit.py
uv run python scripts/eval_retune.py tuning var/base-tuning.json stream,live     # baseline
uv run python scripts/eval_retune.py tuning var/kN.json stream                   # candidates
uv run python scripts/freeze_detector.py --again                                 # once
uv run python scripts/eval_retune.py tuning var/final-tuning.json stream,live
uv run python scripts/hidden_seed_reveal.py
uv run python scripts/eval_retune.py hidden var/hidden-final.json stream,live
# baseline detector: archive of commit f622386 with the old bank.py and old freeze.json
PYTHONPATH=<archive>/src .venv/bin/python <archive>/scripts/eval_retune.py hidden var/hidden-base.json stream,live
uv run python scripts/retune_tables.py
```

All heavy runs took `flock var/heavy.lock` of the main checkout.

## Deviations and disclosures

1. Amendment 1 of the protocol: tuning seed 3004 crashes the twin generator (`org.py` `pick_manager`, `KeyError: 'D00'`). It was replaced by 3009 before any score was computed.
2. Two hidden configs (index 2 and 8, digests in `retune-hidden-final.json`) hit the same crash. As the protocol says, they are reported as blocked and not replaced. The generator defect is for the owner of `twin/`.
3. The first baseline hidden run failed for a tooling reason (`uv run --no-sync` made an empty environment, no result was produced). It was run again with the worktree interpreter. This is the only repeated run.
4. The twin refuses configs without a committed fingerprint. The evaluator writes a temporary copy of the fingerprint file under `var/` with the extra digests. The committed `fingerprints.json` is unchanged.
5. The baseline hidden run uses the old `bank.py` and old `freeze.json` inside an archive of the evaluator commit. Its printed hash is `a722806e...`.
6. Warm-up replay versus stream: the stream `seen` set starts with the few categories of the day 0 changes. The replay (first-model command) starts with all categories of day 0. So `n_unseen` differs on early days. Counts per config are in `meta.warmup_feature_days_different_from_stream` of the JSON files. ADR-0015 test (a) was run on seed 1001 only. This is for the S2 owner.
7. Live mode here approximates production: no database, base = previous day rows, a 7-day delay, state advanced from days with no label only.

## Requirement changes

None. `test_detector_files_match_the_freeze_when_frozen` passes after the refreeze without a text change. The detector tests (`tests/ml`, `tests/sim`, `tests/opsml`) gave 111 passed and 1 skipped before the refreeze (frozen-hash test deselected), and `tests/ml/test_detect.py` gave 10 passed after it.

## Needed from other streams (not done here)

- Refit every saved model after merge. Saved artifacts hold the old detector hash and the old feature version, and are rejected on load.
- Write the dated refreeze decision in `PLAN.md` (the freeze script asks for it).
- Twin generator defect `KeyError: 'D00'` for seeds 3004 and two hidden configs (not edited here).
- Proposed mutation entries (not run): (1) name `seasonal_left_out`, kind replace in `src/nullshift/detect/bank.py`, replace `COMBINED = ("bank", "iforest", "designation", "seasonal")` with `COMBINED = ("bank", "iforest", "designation")`. (2) name `bank_max_tail`, kind replace, replace the `"bank": float(np.mean(sorted(` line with `"bank": max(_tail(pool[k], f[k]) for k in BANK_FEATS),`. Whether a test fails for each is not checked.

## Limits

- Synthetic twin. The same operator held the secret and ran the evaluation (process-blinded only).
- Hidden numbers cover 12 of 14 configs and 92 quiet-normal days. The 1 % false-hold budget is not shown with 95 % confidence in any mode (hidden stream upper bound 2.05 %, live 3.58 %).
- Live mode false holds stay above the budget. The cause was not investigated. A possible cause is the 7-day state lag together with thresholds from about 100 clean calibration days per config. This is inferred, not measured.
- Tuning and hidden sets share the twin generator and its fault model. Gains on mass status (tuning 104 to 120 of 129, hidden 97 to 108 of 121) and the small gains on gradual days hold on both sets. The recall gain at 1 % comes with lower recall at the 2 % and 5 % budgets.
- Gradual episodes: day recall about 50 to 58 % in every mode. Episode recall (any day) is 84 to 86 of 88. Early days of an episode stay missed.
- The old hidden draws (first and second) were not used for any choice and were not run again.

## Addendum: blocked configurations, run after the generator fix, no tuning

Written after the report above. No threshold, candidate or detector file changed. The detector hash is `c224a49bae4cfed4487dcc0a3c4c0324ccbdf579f8fc1a6670692f77236b60f7` (the freeze of this report).

**Cause of the crash.** `staff of grade 3 or lower` can be moved to department `D00` (`managers_by_dept` lists the root there). D00 holds only the root and has no head. When such a person leaves and is rehired, `Org.pick_manager("D00", 3)` finds no candidate and reads `heads["D00"]`, which does not exist. Traced on seed 3004 (variant B): crash on day 555 with person `E000179` (department D00, grade 3, terminated).

**Fix** (`src/nullshift/twin/org.py`, `pick_manager`): without a candidate and without a head the manager is the root. The other path is untouched. `twin/policy.py` is unchanged. The generator hash in `docs/evidence/freeze/fingerprints.json` changed with the file. The old value is kept in `generator_sha256_before_d00_fix`, with a `generator_fix` note. The text of `test_freeze_file_is_valid_and_generator_is_unchanged_since_freeze` is unchanged. It failed once after the edit because the file hash changed. This is a recorded requirement change in the data file, not in the test.

**Tests** (`tests/sim/test_twin_d00.py`, command `uv run pytest tests/sim/test_twin.py tests/sim/test_twin_d00.py`, 20 passed):
- `test_pick_manager_for_the_root_department_falls_back_to_the_root` and `test_seed_3004_variant_b_runs_all_days` both failed before the fix (`KeyError` at `org.py:75`) and pass after it.
- `test_seeds_that_worked_keep_their_bytes`: `run_digest` of seeds 1002 (300 people) and 1001 (1,000 people) equals the value taken before the fix. It passed before and after.

**Run** (one run, all 14 hidden configs, both modes, frozen detector, no config blocked):

```
RETUNE_ONLY=2,8 uv run python scripts/eval_retune.py hidden var/hidden-final-14.json stream,live
```

Evidence: `docs/evidence/detect/retune-hidden-14-final.json` (top level = 14 configs, `subset` = configs 2 and 8). Thresholds in stream mode pool the calibration days of all 14 configs. So the 12-config numbers in this run differ a little from the table above, which pooled 12 (stream complete policy 859 of 1,228 here, 857 before). The detector is the same.

| Mode (budget 1 %) | Metric | Blocked configs 2 and 8 | All 14 configs |
|---|---|---|---|
| stream, served score | fault-day recall | 129/203 (63.5 %, CP 56.5-70.2) | 921/1,431 (64.4 %) |
| stream, complete policy | fault-day recall | 139/203 (68.5 %, CP 61.6-74.8) | 998/1,431 (69.7 %) |
| live, served score | fault-day recall | 133/203 (65.5 %, CP 58.5-72.0) | 1,006/1,431 (70.3 %) |
| stream, complete policy | normal false holds | 0/148 (CP 0-2.46 %) | 12/1,040 (1.2 %, CP 0.60-2.01) |
| live, served score | normal false holds | 1/148 (CP 0.02-3.71 %) | 22/1,040 (2.1 %, CP 1.33-3.19) |
| stream, complete policy | quiet-normal false holds | 0/22 | 0/114 |
| stream, complete policy | gradual day recall | 65/126 (51.6 %) | 415/811 (51.2 %) |
| stream, complete policy | gradual episode recall | 18/18 | 103/106 |
| stream, complete policy | mass status day recall | 23/24 | 131/145 (90.3 %) |
| stream, complete policy | legit with plan held | 2/8 | 15/45 |
| stream, complete policy | legit without plan held | 3/4 | 30/42 |
| stream, complete policy | repair days held | 43/54 | 289/369 |

Classes in the two configs: 148 normal, 203 fault, 8 legit with plan, 4 legit without plan, 54 repair, 13 integrity. The sample is small, so the intervals are wide. The quiet-normal count is 22.

Limit: the two configs came from the same secret and the same pre-registered plan. They were blocked by a generator defect, not chosen. Their numbers do not change any conclusion above. The false-hold rate in live mode stays above the 1 % budget on the 14 configs.
