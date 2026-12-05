# F11 and F15 report (2026-12-05)

Label: measured on the synthetic twin. The fields (`location`, `tenure_days`, `custom`), the calendar and the entitlement catalog are synthetic. No real HR feed was tested. Nothing here is "validated" on a real feed. Protocol: `f11-f15-protocol.md` (with Amendment 1). Branch `project/f11-f15-fields-entitlements-8ec91e`.

## Result in short

- The protocol ran as written. Nothing was tuned or dropped. No candidate selection existed.
- Mixed result, no clear gain. Complete-policy recall at the 1 % budget: tuning seeds 931 to 905 of 1,309 (71.1 % to 69.1 %), fresh draw 949 to 964 of 1,443 (65.8 % to 66.8 %). Served live score: tuning 933 to 926 (71.3 % to 70.7 %), fresh 996 to 985 (69.0 % to 68.3 %).
- The false-hold rate in live mode stays above 1 %: served 25 of 1,017 (2.5 %) on tuning and 25 of 1,060 (2.4 %) on the fresh draw. No change from the new features is visible.
- Holds on legitimate days with a plan rose in all four views (for example live served on tuning 12 to 14 of 31, on the fresh draw 14 to 18 of 47). Cause (inferred, not isolated): a relocation event now changes the observed `location` field. Before, it changed nothing observable.
- The before and after runs differ in two things: the detector and the twin data (new fields, visible relocation). The two effects are not separated. No run isolates the detector change alone.
- The new features are near zero on twin data. The twin faults do not change location, tenure or cost center alone (Amendment 1). So no gain is expected from them, and none is claimed.
- No config was blocked. 13 tuning configs and 14 fresh configs ran.

## Hashes

| | Hash |
|---|---|
| Detector before (`freeze.json` at 56ce866) | `c224a49bae4cfed4487dcc0a3c4c0324ccbdf579f8fc1a6670692f77236b60f7` |
| Detector after | `b1af6585a4e806daf4cbd649381f5dc261d7d7e6560e50f02259fe8aa5f76954` |
| Catalog `ent-1` digest | `961a28f3aa80853010d623446d1a71bff9520ac2b39fda44575cb936d9d21b6d` |

The detector was frozen twice before any evaluation run (a lint fix changed a frozen file after the first freeze). Every run used the second hash. The twin generator hash in `docs/evidence/freeze/fingerprints.json` was updated (rows carry new fields, random streams and events unchanged). Golden run digests in `tests/sim/test_twin_d00.py` follow.

## Numbers at the 1 % budget (fault days, normal false holds)

Before = old code on the old twin (git archive of 487edd3). After = new code on the new twin. Same seeds.

| Set and view | Fault days before | after | Normal false holds before | after | Gradual days | Mass status days | Repair holds | Legit with plan | Legit no plan |
|---|---|---|---|---|---|---|---|---|---|
| Tuning, stream combined | 880 of 1,309 | 846 | 10 of 1,017 | 11 | 438 to 413 of 802 | 120 to 122 of 129 | 255 to 249 of 321 | 9 to 12 of 31 | 33 to 35 of 44 |
| Tuning, stream policy | 931 | 905 | 12 | 13 | 451 to 425 | 120 to 122 | 255 to 249 | 9 to 12 | 33 to 35 |
| Tuning, live served | 933 | 926 | 21 | 25 | 476 to 471 | 122 to 123 | 267 to 261 | 12 to 14 | 36 to 37 |
| Tuning, live policy | 972 | 965 | 22 | 27 | 488 to 479 | 122 to 123 | 267 to 261 | 12 to 14 | 36 to 37 |
| Fresh, stream combined | 868 of 1,443 | 880 | 5 of 1,060 | 6 | 441 to 451 of 901 | 138 to 137 of 147 | 247 to 248 of 326 | 11 to 16 of 47 | 43 to 47 of 54 |
| Fresh, stream policy | 949 | 964 | 8 | 9 | 457 to 467 | 138 to 137 | 247 to 248 | 11 to 16 | 43 to 47 |
| Fresh, live served | 996 | 985 | 25 | 25 | 522 to 518 | 144 to 144 | 266 to 263 | 14 to 18 | 45 to 49 |
| Fresh, live policy | 1,045 | 1,040 | 27 | 26 | 530 to 526 | 144 to 144 | 266 to 263 | 14 to 18 | 45 to 49 |

Quiet-normal false holds, live served: tuning 3 to 2 of 149, fresh 7 to 7 of 155. The other budgets (0.5, 2 and 5 %) are in the JSON files: `docs/evidence/detect/f11f15-tuning-baseline.json`, `f11f15-tuning-final.json`, `f11f15-fresh-baseline.json`, `f11f15-fresh-final.json`. Recall at the 0.5 % and 2 % budgets moves up or down by under 3 percentage points, with no consistent sign.

Reading by item (F1 complete policy, F2 gradual and mass status, F3 served score, F4 hold rates): no target was reached before or after, and no item shows a stable gain. The fall on the tuning seeds (stream combined, minus 34 days) and the rise on the fresh draw (plus 12 days) point in different directions. With these sample sizes they are inside noise. No interval test was run on the difference.

## Commands

```
uv run python scripts/eval_retune.py tuning var/base-tuning.json stream,live     # old code (archive of 487edd3)
uv run python scripts/eval_retune.py fresh  var/base-fresh.json  stream,live     # old code
uv run python scripts/freeze_detector.py --again                                  # once the code was final
uv run python scripts/eval_retune.py tuning var/final-tuning.json stream,live
uv run python scripts/eval_retune.py fresh  var/final-fresh.json  stream,live
```

## Requirement changes in tests

- `tests/sim/test_twin.py`: row fields are `ALL_FIELDS`. Generator hash updated. `tests/sim/test_twin_d00.py`: golden digests updated (events are the same, rows carry the new fields).
- `tests/sre/test_review_ui.py` (B5): context names `regular`, `off`, `promo` replace `weekday`, `weekend`, `mon`.
- `tests/safety/test_live_scoring.py` line 170: the title `Engineer L9` gives a tier-3 entitlement in the catalog. The no-warning check there uses `Engineer L3`.
- The freeze test reads `freeze.json`, so it follows the new hash.

## ID-to-test notes (for `docs/plan-detail.md`)

| ID | Tests |
|---|---|
| F11 ingest accepts and stores fields, old batches load | `tests/ing/test_extra_fields.py` |
| F11 twin emits the fields | `tests/sim/test_twin.py::test_twin_emits_the_f11_fields`, `test_rows_use_only_ingest_fields` |
| F11 detector uses the fields, three contexts, calendar | `tests/ml/test_f11_fields.py` |
| F11 refreeze and fresh draw | this report, `f11-f15-protocol.md`, `f11-f15-fresh-commitment.txt` |
| F15 catalog with version and digest | `tests/ml/test_f15_catalog.py` |
| F15 forbidden pair flagged | `tests/ml/test_f15_catalog.py`, `tests/safety/test_single_privileged_change.py::test_f15_forbidden_pair_is_flagged_in_the_evidence` |
| F15 tier-3 grant forces a hold | `tests/safety/test_single_privileged_change.py::test_f15_tier3_grant_is_a_hold_by_rule_without_the_privileged_flag` |
| Mutations (5 new entries, not run) | `scripts/mutation_check.py`: tier-3 hold, pair flag, catalog digest, cost-center feature, integrity refuses optional fields |

## Limits and not verified

- The mutation run was not done. The 5 entries apply to unique text (checked by search), but no run proved that a test fails for each.
- Migration numbers: none used. Review evidence stores `impact.catalog`, `tier3_grants` and `sod_violations` inside the existing JSON.
- Saved models and the perf model cache carry the old feature and policy version and are rejected on load. `dev_seed --rebuild` and the dev demo were not refitted in this work. `benchmarks/run_tier.py` already names its cache by feature version.
- A separation-of-duty violation is flagged with a warning and does not hold (ADR text). A second role exists only through `custom["extra_role"]`, which the twin never emits.
- First rollout: a batch against an old base without the optional fields shows `location`, `tenure_days` and `custom` as changed for every row.
- `tenure_days` is tenure at the first feed record (reset on rehire). A real feed needs another convention.
- Fresh seeds are a same-operator draw, not independently blinded.
- Seven tests failed in the full run: 5 `tests/sre` tests failed only because the worktree had no `.tools` folder (a symlink fixed it), 2 were the requirement changes above. The 7 and the new DB tests then passed (51 passed). The full suite was not run again after these fixes.
