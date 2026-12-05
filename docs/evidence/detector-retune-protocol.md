# Detector retune protocol (pre-registered, 2026-12-05)

Gap register items F1, F2, F3, F4, F6. Stream S6. Label: synthetic twin only. This file is committed before any edit under `src/nullshift/detect`, `src/nullshift/impact` or `src/nullshift/twin/policy.py`, and before any evaluation run of this stream.

## What this protocol decides

Done for F1 to F4 means: the protocol runs as written and the measured numbers are reported, including the ones that get worse. It does not mean a number is reached. No target (95 % recall, 1 % false holds) is a pass condition here.

Source of the target families: the register rows (hidden second draw of 2026-12-03) show weak gradual episodes, weak mass status and many repair-day holds. That draw is historical evidence. It is not used to choose, order or tune any change. Every choice below uses only the tuning seeds.

## Data split

| Use | Data | Rule |
|---|---|---|
| Fit | days 0 to 364 of every seed | as in `eval_detect.py` |
| Thresholds | calibration days 365 to 514, clean normal days, pooled over tuning seeds (stream mode) or per seed (live mode) | as in `eval_detect.py` |
| Tuning evaluation | days 515 to 729 (development and test splits) of the tuning seeds | the only data on which a change may be judged |
| Tuning seeds | 1001 to 1005 (variant A) and 3001 to 3008 (variant A for odd, variant B for even), 1000 people, default rates | fixed now. No seed is added or removed later |
| Hidden evaluation | 14 configs (7 variant A, 7 variant B, 1000 people) derived from the committed secret (F6, below) | evaluated once, after the refreeze. Never used to choose anything |
| Historical hidden draws (first and second) | `docs/evidence/detect/hidden-*.json`, `hidden2-*.json` | context only. Not rerun. Not tuned on |

The twin generator (`src/nullshift/twin/*.py`, including `policy.py`) stays unchanged. No candidate edits `policy.py`.

## Metrics

All at the hold budget of 1 % on calibration days unless stated (0.5, 2 and 5 % are reported too). Unit: one batch day. Class rules are those of `eval_detect.py` (`cls_of`).

| ID | Metric | Item |
|---|---|---|
| M1 | Fault-day recall of the complete policy (combined rule or a new blocking integrity violation), with Clopper-Pearson interval | F1 |
| M2 | Gradual: day recall and episode recall (key = config and episode id) and detection delay | F2 |
| M3 | Mass status: day recall | F2 |
| M4 | Served combined score: fault-day recall of `Loaded.hold` at budget 0.01 (no integrity rule), live mode | F3 |
| M5 | Hold rates on legitimate days with plan, legitimate days without plan, and repair days | F4 |
| M6 | False-hold rate on normal days, and on quiet-normal days | all |
| M7 | Normal hold rate needed for 95 % recall (descriptive only) | F1 |
| M8 | Day recall by family and by severity bin | all |

Quiet-normal day: a normal day whose three previous days are also normal class (no fault, legitimate, repair or integrity label). It removes carry-over from episodes.

Two modes. Stream mode: `bank.Stream` as in `eval_detect.py`. Live mode: features from `review/state.py` (`features`, saved state advanced by checked days only, 7 days of label delay, base = previous day rows), a model built by `training/artifact.build(..., shape="live")`, thresholds per seed from that artifact, hold by `Loaded.hold`. Both modes run for the baseline and for the final detector. Live mode approximates the production flow (no database, no real batch generations).

## Candidate changes (fixed list, 5 of at most 6)

Each has fixed parameters. No parameter is swept.

1. K1 `context()` adds the first and the last weekday of the month as own contexts (weekday count only, no holiday calendar).
2. K2 `COMBINED` adds `seasonal` (robust z of `n_chg` by context).
3. K3 `BANK_FEATS` adds `n_fam_mis` and `n_pol_viol`.
4. K4 Isolation Forest uses 500 trees (was 200).
5. K5 `bank` score is the mean of the two largest tail scores (was the maximum).

No window or CUSUM term enters the hold score (ADR-0015 rule 6). So no candidate targets gradual days directly. The gradual and mass-status results are measured and reported as they come out.

## Selection and stopping rule

1. Run the baseline (current frozen detector) on the tuning seeds in stream mode. Record it.
2. Take K1 to K5 once, in this order. Each is tried on top of the changes kept so far.
3. Keep a candidate only when all of these hold on the tuning evaluation days (stream mode, pooled):
   - the all-fault-day recall of the combined score at the 1 % budget rises by at least 1.0 percentage point against the kept set before it,
   - the quiet-normal false-hold rate is at most the larger of 1.0 % and the baseline quiet-normal rate (the false-hold budget, rejects on breach),
   - no ML family day recall falls by more than 5 percentage points,
   - the repair-day hold rate rises by at most 5 percentage points.
4. Stop after K5. No second pass, no new candidate, no parameter change. A dropped candidate stays dropped.
5. Then: run the detector tests, run `scripts/freeze_detector.py --again` once (record old and new hash), refit the live-shaped model, run live mode on the tuning seeds for the final detector.
6. Then the hidden step. Anything found after it is reported and not fixed in this stream.

## Hidden step and reporting

- One reveal (`scripts/hidden_seed_reveal.py`) after the refreeze. One evaluation run of the final detector and one of the baseline detector (code at the commit before the first detector edit) on the same revealed configs, in both modes. The baseline run gives the paired before value on fresh seeds. Failure of a run for a tooling reason may be repeated and is disclosed. A repeat for a result reason is not allowed.
- `docs/evidence/detector-retune-report.md` reports: every metric M1 to M8 before and after (tuning seeds, both modes; hidden configs, both modes), each candidate with kept or dropped and its numbers, the old and new freeze hashes, the commands, the requirement changes, and the limits. Metrics that got worse are shown in the same table.
- Evidence files are JSON next to the report in `docs/evidence/detect/retune-*.json`.

## F6: commit-reveal seed

- `scripts/hidden_seed_commit.py` makes a 256-bit secret, stores it under `var/secrets/` (mode 0600, git-ignored) and writes only its SHA-256 and a UTC timestamp to `docs/evidence/hidden-seed-commitment.txt`. That file is committed before any evaluation run of this stream.
- `scripts/hidden_seed_reveal.py` checks the secret against the committed hash and derives the 14 configs (64-bit seed i = first 8 bytes of SHA-256 of secret, a fixed label and i). The evaluator calls the same function.
- The result is labelled **process-blinded**: the seeds do not exist in any form before the commitment, and no stream could choose them. The residual: the same operator who holds the secret also runs the evaluation. A second person who generates the secret would remove this residual. This is not done here.

## Recorded limits

- Synthetic twin. No real data.
- The detector tests include a frozen-hash test. After the refit it must read the new hash. That is a recorded requirement change and is the only reason to edit that test.
- Saved models carry the old detector hash and the old feature version. After the refreeze they are rejected on load. They must be refitted (a lead action after merge). Written in the report.

## Amendment 1 (2026-12-05, before any result was seen)

Seed 3004 (variant B) stops inside the twin generator with `KeyError: 'D00'` (`twin/org.py` `pick_manager`). The generator is outside this stream. The simulation of all 13 tuning seeds was tried once, only to find this crash, and no score was computed. Seed 3004 is replaced by seed 3009 (variant B). The list is now: 1001 to 1005, 3001, 3002, 3003, 3005, 3006, 3007, 3008, 3009. The generator defect is reported to the lead. If a hidden config crashes the same way, the run is reported as blocked for that config and the config is not replaced.
