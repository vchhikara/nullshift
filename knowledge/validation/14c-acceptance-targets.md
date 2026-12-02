# NullShift | Source section 14.3

### 14.3 Proposed initial acceptance targets

| Metric | Proposed target and protocol | Interpretation |
|---|---|---|
| Unapproved effect leakage | **0** operations for held/rejected/invalid batches across all deterministic and fault-injection cases | Critical invariant; zero observed failures is not proof of zero future failures |
| Mass incident detection | 100% holds for predefined severe mass-error suite; >=95% severe incident recall on blinded diverse scenarios, with interval and counts | Deterministic hard guards may contribute; report ML-only and combined performance separately |
| Normal hold burden | <=1% false quarantine on adjudicated ordinary valid batches; report benign reorg holds separately and combined | Proposed workload objective; per-tenant confidence intervals and reviewer effort necessary |
| Comparative quality | Beat tuned fixed threshold proxy in recall at equal hold budget or lower hold burden at equal recall; no severe scenario regression | PR-AUC, precision, recall, cost curve, calibration; compare with paired/block bootstrap |
| Review burden | Median investigation <=5 min for routine synthetic holds, p95 <=15 min, excluding source-owner response | Requires scripted usability tests with actual reviewers; no observed human benchmark here |
| Explainability | Every hold identifies reason, cohort/attribute, observed/expected values, model/policy and payload hash; report explanation correctness against known injections | A generic "anomaly score high" does not pass |
| Seal-to-decision latency | p95 <=60 s for 100k-employee full snapshot; <=5 min for 1M full snapshot on declared reference machine (e.g., 8 CPU cores/32 GB RAM, local SSD) | Proposed engineering goal; no timing measured; source retrieval separate |
| Batch throughput | Sustained 100k full-snapshot rows/min at reference workload with 3 concurrently independent tenant batches; monitor p95 and memory | Target not vendor result; adjust after workload profile; target publishing separately limited by IGA |
| Replay and recovery | Exact original score/decision reproducible with pinned inputs/models; all crash points preserve approval and no duplicate logical effects in supported sink; ambiguous sink outcomes halt | Reproduce scores within declared numeric tolerance when floating point differs; exact canonical digest/decisions |
| Durability | RPO 0 for committed decisions under single-process failure with healthy durable DB; proposed disaster RPO <=15 min, RTO <=1 h on tested backup/restore | Separate host/disk loss from process restart; verify actual backup configuration |
| Security | No unauthorized tenant reads/releases or raw-source publication in integration tests; all release actions authenticated/audited; no unmitigated critical findings in chosen scanners | Test negative permissions and bypasses, dependency audit; not security certification |
| Integration | Mock REST source plus one supported stock IGA adapter; complete pagination, stale versions and retry tests | Achieving mock-only acceptance is not real IGA compatibility |
| Adaptation | New verified normal regime improves hold burden vs frozen baseline, while preserving severe-case recall; rejected data cannot enter champion training | Evaluate time-to-adapt, false negative changes and model rollback |
| Maintainability | One-command local reproducible demo/test from pinned dependencies; documented configuration, threat model, API contracts, backup and recovery | No proprietary service requirement; source and license inventory |

**Statistical burden:** if observing zero false holds in `n` independent normal batches, the approximate one-sided 95% upper bound is `3/n`; to support an upper bound near 1% needs about 300 independent normal batches. Daily autocorrelation and repeated generator scenarios reduce effective sample size; use block intervals or report weaker evidence. At low incident prevalence, recall and false-positive rate alone can conceal reviewer burden: with 0.1% hypothetical incident prevalence, 95% recall and 1% FPR, precision is approximately 8.7% (`0.00095/(0.00095+0.00999)`); most alerts would be benign. This is an illustrative calculation, not an observed prevalence. Report workload-normalized holds per tenant/week and expected reviewer minutes. Do not claim calibrated probabilities without representative labels. Separate safety abstentions due to missing/ambiguous inputs from statistical anomalies.

