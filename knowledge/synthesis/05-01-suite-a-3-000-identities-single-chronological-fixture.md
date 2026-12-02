## 5. Critical Assessment of Existing Experimental Evidence

### 5.1 Suite A: 3,000 identities, single chronological fixture

The first archive's `08-Synthetic-Data-Generation/generate.py`, `validate.py`, `fixture/`, and `12-Benchmarking/evaluate.py` implement a stateful synthetic HR stream of 420 logical days, with 3,000 initial identities, 16,383 observed event rows and 14,546 intended event rows. There are 180 training, 120 calibration and 120 test days. All training/calibration days are known fault-free by generator construction; the final 120 contain 14 fault-days and 106 nonfault-days (including four legitimate exceptional scenarios). Fault prevalence is 11.7%, not a field estimate. The full fixture was regenerated and matched its retained files byte-for-byte, including true-state replay and population exposure assertions. The original evaluation was rerun using installed scikit-learn 1.8.0; its complete metrics JSON matched the retained results. This verifies reproducibility for the supplied seed and methodology, not independent generalization.

**Measured batch-day results, recomputed from `IADS-01/12-Benchmarking/results/test_scores.csv` and `metrics.json`:**

| Detector | TP | FP | FN | TN | Precision | Recall | False flag rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Volume MAD | 7 | 13 | 7 | 93 | 35.0% | 50.0% | 12.3% |
| Multifeature MAD | 7 | 7 | 7 | 99 | 50.0% | 50.0% | 6.6% |
| Isolation Forest | 5 | 6 | 9 | 100 | 45.5% | 35.7% | 5.7% |
| Always release | 0 | 0 | 14 | 106 | undefined | 0% | 0% |
| Always hold | 14 | 106 | 0 | 0 | 11.7% | 100% | 100% |

The first two detectors use weekday/weekend medians and maximum absolute standardized deviations. The fixed scale floors are 0.001 for `_rate` features and 0.02 for other features; these stabilize divisions but alter relative feature weight. Isolation Forest uses numeric aggregate features plus weekend, 100 trees, random seed 1739 and a held-out score rank. A shared empirical tail threshold `p <= 0.05` is computed from 120 calibration batches; the minimum rank tail is 1/121. The nominal threshold did not control test-period false flags at 5%, consistent with changing reference distributions and temporal dependence. The measured outcome is model flags, not actual release or quarantine decisions.

| Scenario (test days) | Volume MAD | Multifeature MAD | Isolation Forest |
|---|---:|---:|---:|
| Mass title (1), bulk status corruption (1), correlated corruption (1) | 3/3 | 3/3 | 3/3 |
| Duplicate/replay (1), incomplete feed (1) | 2/2 | 2/2 | 2/2 |
| Delayed synchronization (1), missing attributes (1) | 2/2 | 2/2 | 0/2 |
| Gradual corruption (7) | 0/7 | 0/7 | 0/7 |
| Legitimate reorganization, relocation, title revision (3) | 3/3 | 3/3 | 3/3 |
| Legitimate acquisition (1) | 0/1 | 0/1 | 0/1 |
| Ordinary nonfault days (102) | 10/102 | 4/102 | 3/102 |

**Why gradual corruption failed:** days B0390–B0396 introduce 3, 6, 9, 12, 15, 18, 21 erroneous designation assertions (84 injection rows), spread across employees on top of ordinary activity. None of the three detectors contains a cumulative residual, transition-specific novelty or persistent reference-versus-approved divergence test. The mass-title error uses an explicitly invalid value and is easy to detect on volume; gradual faults change to `BAND_ERR`, but the evaluated feature set records transition concentration rather than rarity/validity of the target category. The smallest empirical tail values during gradual corruption were 0.09091 for volume, 0.12397 for multifeature and 0.06612 for Isolation Forest, all exceeding 0.05. This is an observed threshold failure, not evidence that gradual faults are unobservable. A versioned controlled vocabulary check might catch this particular injected label deterministically; a realistic second experiment must use incorrect but valid designations to test statistical persistence. Do not claim an untested CUSUM fixes this benchmark.

The legitimate title revision changes 1,000 employees; reorganization correlates department and manager changes; relocation changes a large location cohort. High deviation is expected even when correct. All three models flag these three cases. A legitimate reorganization is a false *fault-classification* flag, but might be an appropriate governance review if independent authorization is not available. The evidence requires reporting ordinary and planned exceptional review workload separately, not labeling every legitimate hold a system defect. The acquisition activates a fixed set of inactive workers and is not a genuinely new company merge; it was not flagged.

Important limitations in code and generator:

- Injected faults are an overlay on each day and do not mutate the intended truth state. Thus the gradual episode is repeated small source corruptions, not a persistent corrupted candidate state accumulating through approved generations. The generator can show daily detector misses but not full poisoning or dependent-delta recovery.
- Observed replay uses a global set of event IDs in chronological order, including previously faulty/unapproved inputs. A production ledger must distinguish seen duplicates, applied operations and conflicting IDs, with durable retention. A replay flag is not itself authorization to drop an event. Some intentionally delayed rows still have source-provided before-values; production must validate source version lineage.
- The denominator is active pre-day exposure, including managers, while status changes can involve inactive workers and the simulated normal movements exclude managers. This is an imperfect exposure definition; status, creation and manager cohorts need distinct denominators. Concentration ratios default through `max(1, denominator)`, obscuring undefined cases; explicit no-events and no-support flags are preferable.
- Metadata declares `delivery_complete` and the model uses it as a feature. In a real gate an incomplete batch is a deterministic nonrelease condition. Comparisons should report anomaly-only performance separately from completeness rejection. The fixture has no authentic REST snapshot token, real policy/entitlement effects or true dynamic workforce expansion.
- Only a single generator, seed and fault schedule are present; calibration and test distributions differ and the fourteen fault-days include a correlated seven-day episode. No meaningful general-purpose uncertainty interval follows from treating all 120 days as independent. No fixed count/percentage baselines were actually evaluated in this suite.

**Decision:** retain this fixture as a reproducible regression and diagnosis case, not a model-selection test after inspecting its outcomes. Its strongest evidence is the value of complementary features over pure total-volume detection in this particular experiment and the need for longitudinal and explicit integrity features.

