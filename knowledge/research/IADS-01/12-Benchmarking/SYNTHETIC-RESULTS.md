# Executed baseline comparison (synthetic only)

Actual run from [evaluate.py](evaluate.py) using the generated fixture. 180 training days, 120 calibration days, 120 chronological test days, 14 fault-labeled test batches and 106 nonfault test batches. Fit on training only; calibrate each score using the same rank rule at α=0.05; labels read after scores computed. This alpha is an illustrative experiment setting, not a universal threshold or validated false-alarm guarantee. Weekday/weekend robust medians, fixed scale floors and maximum standardized absolute deviations; Isolation Forest uses 100 trees, random_state 1739, auto subsample, one job, no automatic library label. scikit-learn version actually installed: 1.8.0. No dependency installed.

| Model | TP | FP | TN | FN | Precision | Recall | False hold rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| volume_mad | 7 | 13 | 93 | 7 | 35.0% | 50.0% | 12.3% |
| multifeature_mad | 7 | 7 | 99 | 7 | 50.0% | 50.0% | 6.6% |
| isolation_forest | 5 | 6 | 100 | 9 | 45.5% | 35.7% | 5.7% |
| always_release | 0 | 0 | 106 | 14 | n/a | 0.0% | 0.0% |
| always_hold | 14 | 106 | 0 | 0 | 11.7% | 100.0% | 100.0% |

## Scenario-level held / total

| Scenario | Fault label | volume_mad | multifeature_mad | isolation_forest |
|---|---:|---:|---:|---:|
| bulk_corruption | 1 | 1/1 | 1/1 | 1/1 |
| correlated_corruption | 1 | 1/1 | 1/1 | 1/1 |
| delayed_sync | 1 | 1/1 | 1/1 | 0/1 |
| duplicate_replay | 1 | 1/1 | 1/1 | 1/1 |
| gradual_corruption | 1 | 0/7 | 0/7 | 0/7 |
| incomplete_feed | 1 | 1/1 | 1/1 | 1/1 |
| legitimate_acquisition | 0 | 0/1 | 0/1 | 0/1 |
| legitimate_relocation | 0 | 1/1 | 1/1 | 1/1 |
| legitimate_reorg | 0 | 1/1 | 1/1 | 1/1 |
| legitimate_title_revision | 0 | 1/1 | 1/1 | 1/1 |
| mass_title | 1 | 1/1 | 1/1 | 1/1 |
| missing_attributes | 1 | 1/1 | 1/1 | 0/1 |
| normal | 0 | 10/102 | 4/102 | 3/102 |

## Interpretation
These are measured outputs for this single synthetic fixture, not validated production performance. Multifeature MAD reduced false holds relative to volume-only at equal total detected faults; Isolation Forest missed more faults at this operating point. Gradual errors are challenging; legitimate large changes cause holds. Inspect per-scenario results rather than concluding one algorithm is universally better. The scenario schedule and rates were chosen by the simulator author; no independent sample or uncertainty interval, no observed real-world access effects, no systematic sensitivity analysis. The multifeature baseline uses observed row patterns and completeness; the replay feature retains observed event IDs (not a model reference), which would need bounded/versioned retention at scale. For a real gate enforce deterministic data-quality failures separately; these are comparative scoring experiments, not release decisions. The fixed scale floors and rank operating point were chosen for demonstration and not optimized. Further evaluation should test legitimate provenance, slow drift and unseen error types under independent seeds, and compare fixed policy safeguards.

Artifacts: [metrics JSON](results/metrics.json), [batch features](results/batch_features.csv), [test scores](results/test_scores.csv). [Fixture validation](../08-Synthetic-Data-Generation/VALIDATION.json).
