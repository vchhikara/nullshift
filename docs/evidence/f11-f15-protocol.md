# F11 and F15 detector refreeze protocol (pre-registered, 2026-12-05)

Gap register items F11 and F15, ADR-0017. Label: synthetic twin only, synthetic fields, synthetic entitlement catalog. No real HR feed was tested. This file is committed before any edit under `src/nullshift/detect`, `src/nullshift/impact`, `src/nullshift/twin` or `src/nullshift/ingest`, and before any evaluation run of this work. It follows the style of `detector-retune-protocol.md`.

## What this protocol decides

Done means: the protocol runs as written and every number is reported, including the ones that get worse. No recall or false-hold target is a pass condition. The change is the owner's order (ADR-0017). It is not a tuned improvement. So the design below is fixed and there is no candidate selection, no sweep and no second pass.

## Fixed design (decided now, from the ADR, before any result)

Canonical record (`ingest/canon.py`, one new set of optional fields):

- `location` (string or null), `tenure_days` (integer or null, tenure at the first feed record of the person, reset to 0 on rehire), `custom` (map of string to string). Old payloads without these fields still load. Old stored batches are never rewritten.
- Weekday context: three contexts (`regular`, `off`, `promo`) from a versioned synthetic calendar (`detect/calendar.py`): `off` = weekend or listed holiday, `promo` = the first three working days of April and October, else `regular`. The twin takes its holiday list from the same module (one source).
- The twin emits the fields. `location` is the latent location (a relocation event now changes the observed field). `custom` carries one key, `cost_center`, which follows the department in truth. A department fault changes the observed department only, so the cost center then disagrees. This coupling is a generator design choice made here, before measurement. It favors the new feature `n_cc_mis`. It is reported as a limit.

Detector (feature version change):

- New features: `n_loc` (changed rows with a changed location), `n_cust` (changed rows with a changed custom map), `n_cc_mis` (changed rows whose cost center differs from the most common cost center of their department), `n_short_priv` (privileged grants for people with tenure under 90 days).
- `BANK_FEATS` adds the four new features. `COMBINED` stays `("bank", "iforest", "designation", "seasonal")`. The Isolation Forest sees the new features through `NAMES`. Nothing else in the detector changes. `MIN_CONTEXT` stays 8.
- The context function uses the calendar module. The `mon` context is gone (three contexts).

Impact (F15, `impact/`):

- `impact/catalog-1.json`: role to entitlement bundles, privilege tiers 1 to 3 per entitlement, separation-of-duty pairs, a version and a digest. `roles-1` is replaced by the catalog version `ent-1` (`POLICY_VERSION`). The twin `privileged` flag rule stays as the synthetic HR flag.
- `evaluate()` adds `tier3_grants`, `sod_violations` and the catalog digest. Rule `gov-rules-1` holds a batch with a tier-3 grant (it only adds a hold). A separation-of-duty violation is flagged in the evidence and gives a warning. It does not hold on its own (ADR text: "flagged").

## Data

| Use | Data | Rule |
|---|---|---|
| Fit and thresholds | days 0 to 364 and 365 to 514, as in `eval_retune.py` | unchanged |
| Tuning seeds | 1001 to 1005, 3001, 3002, 3003, 3005, 3006, 3007, 3008, 3009 (13 configs, the list of the S6 retune) | one baseline run and one final run. Nothing is chosen from them |
| Fresh draw | 14 configs (7 variant A, 7 variant B, 1000 people), seeds drawn once on 2026-12-05 and kept in `var/hidden/f11f15-seeds.json` | their SHA-256 is in `docs/evidence/f11-f15-fresh-commitment.txt`, committed before any run. Not used for any choice |

None of the fresh seeds has been run on any code before the final detector run. The baseline run on the fresh draw uses the code of the commit before the first edit of this work (git archive), with the same seeds.

## Metrics

M1 to M8 of `detector-retune-protocol.md`, in both modes (stream and live), budgets 0.5, 1, 2 and 5 %, reported at 1 % in the summary. F1 (complete-policy recall), F2 (gradual, mass status), F3 (served score recall) and F4 (hold rates on legitimate and repair days) are read from them as in the S6 report.

## Run order (no loops)

1. Commit this file and the commitment file.
2. Change the ingest, the twin, the detector and the impact code and the tests. Do not run any evaluation on the fresh draw.
3. Baseline on the tuning seeds with the old code (git archive of the commit before the edit): `eval_retune.py tuning ... stream,live`.
4. `scripts/freeze_detector.py --again` once. Record the old and the new hash.
5. Final run on the tuning seeds, then one run on the fresh draw (final code) and one on the fresh draw (old code).
6. Report the old and the new numbers side by side with the same tables as the S6 report. Stop.

Stop rule: if a number gets worse (for example recall at 1 % budget falls, false holds rise) the code is not edited again in this work. The result is reported and the lead decides. A run that fails for a tooling reason may be repeated and is disclosed. A repeat because of a result is not allowed. A config that crashes in the twin is reported as blocked and not replaced.

## Recorded limits

- All fields and the catalog are synthetic. The twin faults do not touch `location`, `tenure_days` and the cost center except through the department coupling above. So the new features can add little for most families. That is a property of the synthetic data, not a finding about real feeds.
- The word "validated" is not used for a real feed anywhere.
- The twin generator hash and the golden run digests change because rows carry new fields. The random streams do not change (same events). This is recorded as a requirement change.
- Saved models and the perf model cache carry the old feature version and policy version. They are rejected on load and must be refitted.

## Amendment 1 (2026-12-05, before any result was seen)

The matched-pair test (SIM-02) failed: a legitimate reorg moved the cost center and the department fault did not, so the two had a different field set. The shared change function `cohort_remap` now also rewrites `custom.cost_center`, so a department fault and a reorg look alike. The line in "Fixed design" about the department fault leaving a stale cost center is withdrawn. `n_cc_mis` stays a feature. The twin has no fault that corrupts the department alone, so `n_cc_mis` is expected to stay near zero on twin data. No evaluation had run on the new code when this was written. The baseline run on the old code was already started and does not depend on it.
