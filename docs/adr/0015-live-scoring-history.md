# ADR-0015: Live scoring history (gap register A1, A2, A3, A4, A5, A6)

Status: Accepted by the owner (2026-12-05). Design only. No code yet.
Requirements: ML-02, ML-04, ML-08
Evidence: `docs/review/gap-register-2026-12-05.md`.

## Context

`review/assess.py` builds a fresh `Extractor` for each batch. The offline `Stream` keeps one extractor across days. The difference was measured on 2026-12-05 (dev seed 1001, 86 days, the `bank` channel only):

- Mean `n_rare_title` is 15.09 live and 6.35 in the stream. Every title change is rare when the transition counts start empty.
- Mean `n_rare_dept` is 2.55 live and 0.03 in the stream.
- Mean `n_unseen` is 3.08 live and 1.41 in the stream.
- Days above the 99th-percentile calibration threshold: 42 live and 36 in the stream, of 86.

So the committed detection results describe the stream path. The live path scores differently. Plans (A3) and CUSUM (A4) are also missing live.

## Options

1. **Replay at assess time.** Rebuild the extractor from the last N reconciled batches of the domain. No new state. The cost grows with N and needs every old artifact.
2. **Saved extractor state.** Save the extractor state (transition counts, seen categories, orphan and cycle counts, CUSUM value) in the content-addressed store. Advance it only when a batch is reconciled. Assess loads the state of the base generation.
3. **Retrain on the live shape.** Train the model with the same fresh-extractor features. The model then matches the live path. The offline evidence would need a new freeze and a new hidden draw.

## Decision (owner answers 2026-12-05)

The owner chose a learned model whose saved scoring state follows the live feature shape. This joins options 2 and 3. Rules:

1. **Training rows are live-shaped.** `training_eligible` already reads `assessment.evidence.features`, and those features come from the live path. Once the live path restores saved state, training and serving use the same features.
2. **State advances only from checked data.** The state (transition counts, seen categories, orphan and cycle counts, CUSUM value) advances after a batch is reconciled and labelled `verified_clean`. This is the gate `training_eligible` already uses. A held, rejected, unlabelled or unreconciled batch never changes it. This limits poisoning.
3. **No change to frozen files.** Scoring replays the base state with split `live` (read only). The advance step replays the batch with split `train`, which the frozen `Extractor` already treats as "update the counts".
4. **Warm start.** A new tenant or domain needs a warm-up replay of its history through the same code. This joins gap E2 (first-model command).
5. **Refit.** Models trained on offline features get one refit on live-shaped rows. Until then the evidence says "model trained on offline features".
6. **CUSUM (A4), final.** It runs as a separate drift watch with saved state. It shows in the evidence as a note ("slow drift running: value and days") and it raises a low-urgency alert to the owner of the source. It does not enter the hold score and it never holds or releases a batch alone. Reason: every batch already waits for a person, a sum over many days gives the reviewer context a single day lacks, and in the 2026-12-03 runs it added many false holds (122 of 754 normal days on the second hidden draw) when it joined the score. The owner confirmed this on 2026-12-05.
7. **Elapsed days (A6).** Assess records the days between base and candidate. A gap above one day adds a warning and a per-day rate to the evidence. The score is not divided by days. The owner confirmed this on 2026-12-05. Revisit when the owner decides gap D5 (automatic pass-through).
8. **Tests.** (a) Replay one twin seed through `Stream` and through the live path with saved state: equal features every day. (b) A rejected, unlabelled or unreconciled batch leaves the state unchanged. (c) A mutation entry for the advance rule.

## Consequences

- The "rare" rule (count below 2) loosens as counts grow. Watch the false-hold rate after the first refits.
- A new migration may hold the pointer from a domain generation to its state digest (0009 or later).
- Offline detection evidence stays valid for the frozen detector. Live behaviour needs its own matched evaluation after the refit.

## Evidence fields

`assess` adds these keys to `assessment.evidence`. Other components read them by these names.

| Field | Type | Meaning |
|---|---|---|
| `drift` | `{"value": float, "days": int, "alert": bool}` | CUSUM drift watch. `value` is the sum after this batch. `days` is the run of days with a value above 0. `alert` is true above 6.0. Read only: the saved value moves only in `advance`. It never enters `score` or `hold`. When `alert` is true, `warnings` also holds a low-urgency text. |
| `elapsed_days` | int | Calendar days between the as-of of the base batch and of this batch. 1 when there is no base. |
| `rate_per_day` | float or null | `n_chg / elapsed_days` when `elapsed_days` is above 1, else null. The score is not divided. |
| `unsupported_cohort` | bool | True when this batch has a title or department the saved state has not seen (`n_unseen` above 0). |
| `state_note` | text | Empty when the batch used saved state and a live-shaped model. Otherwise `no saved scoring state: counts start empty` and/or `model trained on offline features`. A model is live-shaped when its artifact params hold `feature_shape: "live"` (the first-model command sets it). |
| `warnings` | list of text | Gap warning (`elapsed_days` above 1) and the drift alert text. |
| `authorization.plans` | list | Plan records used for this batch (argument of `assess` or key `plans` of the sealed manifest). |
| `impact.plan_covered` | list of ids | Changed ids that a plan explains. They are removed from the change set before the features are computed, as `Stream.features` does. |

## Build notes (2026-12-05, stream S2)

- Scoring restores a copy of the saved state and replays the batch with split `train` on that copy. The frozen extractor counts a repeated move inside one day only when the split is `train`. With split `live` the features differ from the stream on some days (test `test_live_features_with_saved_state_equal_the_stream_every_day`). The saved state is not changed by scoring. This refines decision rule 3.
- Table `scoring_state` (migration 0011, function `ns_scoring_state_add`) points from a domain to its latest state digest. The function accepts a batch only when `training_eligible` lists it (reconciled, verified clean by another person, label delay passed). A new row must name the current latest state (compare and swap). A domain without state gets one warm-up row from the first-model command.
- The saved state lags the batches by the label delay (7 days by default). Assessment uses the latest saved state with the base batch rows as `prev`.
- The orphan and cycle counts in the saved state are information. Scoring computes them from the base rows, as the stream does from the day before.
- The 60-day minimum counts distinct days (F13). `artifact.load` sets `n_days` to the number of distinct dates in the training rows.

## Deviation recorded on 2026-12-05 (live scoring stream)

Rule 3 said scoring replays the base state with split `live`. The built code restores a copy of the saved state and replays the batch with split `train` on that copy, and the saved state itself never changes. Reason: with split `live` the features differ from `Stream` on day 92 of seed 1001 (`n_rare_title` 4 against 3), because the frozen extractor counts a repeated move inside one day only with split `train`. The equality test covers days 1 to 119 of seed 1001 (day 0 is skipped). The saved state trails by the label delay (7 days by default), because `ns_scoring_state_add` accepts only batches that `training_eligible` lists.
