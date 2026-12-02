# Actual exploratory synthetic experiment results

## Evidence and scope

Executed original Python implementation on synthetic sparse deltas: 420 simulated days per run, 3 seeds (41, 72, 103), 3 completed populations (1k, 10k, 100k). Each run contains 100 held-out test days: 26 fault-positive and 74 fault-negative days. This 26% test prevalence is deliberately enriched and not a field estimate. Nine completed main runs (900 test batch-days), one preliminary run and 14 passing local unit tests. All models and validation policies were applied to each seed. The 1M run timed out; no result exists. No real HR/IGA records or target systems accessed.

Direct artifacts in `../13-Reference-Implementations/evidence/`: per-run result.json (including config, environment, confusion matrices, AP and PR-AUC, validation scores, family counts, episode delays, event metrics and whole-process timing/RSS), batch_scores.csv (calibration/validation/test daily scores and truth), stdout logs, preliminary run, aggregate CSVs, unit-tests.log, environment.txt and timeout note. `aggregate.py` produces the summaries. Synthetic truth is reproducible from seed/config; raw event scores are not persisted, event results aggregated. Original code included. `requirements.txt` pins direct versions only; transitive environment recorded but not a fully hash-locked environment.

### Main batch-level results (measured, aggregated from files)

Pooled confusion counts across three seeds at each size; recall and false quarantine computed from summed counts, AP is unweighted mean of per-run average precision. Each row has 78 fault and 222 legitimate days. Review flags are model thresholds only, not real quarantine policy or human decisions.

| Employees | Detector | TP | FP | FN | TN | Recall | False quarantine | Mean AP |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | Designation-rate only | 28 | 27 | 50 | 195 | 35.9% | 12.2% | 0.463 |
| 1,000 | Robust multifeature | 9 | 16 | 69 | 206 | 11.5% | 7.2% | 0.495 |
| 1,000 | Isolation Forest | 46 | 13 | 32 | 209 | 59.0% | 5.9% | 0.763 |
| 1,000 | Rank ensemble | 31 | 14 | 47 | 208 | 39.7% | 6.3% | 0.683 |
| 10,000 | Designation-rate only | 50 | 60 | 28 | 162 | 64.1% | 27.0% | 0.545 |
| 10,000 | Robust multifeature | 73 | 15 | 5 | 207 | 93.6% | 6.8% | 0.841 |
| 10,000 | Isolation Forest | 42 | 9 | 36 | 213 | 53.8% | 4.1% | 0.799 |
| 10,000 | Rank ensemble | 60 | 11 | 18 | 211 | 76.9% | 5.0% | 0.821 |
| 100,000 | Designation-rate only | 62 | 133 | 16 | 89 | 79.5% | 59.9% | 0.411 |
| 100,000 | Robust multifeature | 66 | 12 | 12 | 210 | 84.6% | 5.4% | 0.864 |
| 100,000 | Isolation Forest | 42 | 10 | 36 | 212 | 53.8% | 4.5% | 0.812 |
| 100,000 | Rank ensemble | 51 | 10 | 27 | 212 | 65.4% | 4.5% | 0.843 |

These are exploratory fault detection results under this generator. They do not compare equivalent realized test review rates, and cannot establish general detector superiority. Precision, trapezoidal PR-AUC, per-seed values and thresholds are in aggregate CSV and run JSON. Do not extrapolate PR to production prevalence. With only three seeds and recurrent scenarios, pooled values are descriptive, not independent-sample confidence intervals.

### Findings and failure analysis

- At 1k, IF had the best mean AP and observed recall among the tested configurations. Robust selected a threshold with no test flags in two runs; the ensemble did so in seed 41. A finite 50-batch rank reference has resolution 1/51 and many extreme values tie. A policy maximizing recall under a tight validation workload constraint can choose above the saturated maximum; an apparently high AP does not guarantee useful decisions. The model should expose abstention and score support, not automatically pass all batches when a threshold cannot meet policy objectives.
- At 10k and 100k, robust residuals achieved higher pooled recall at the chosen thresholds than IF or fusion, while IF sometimes had lower false quarantine. Fusion is not necessarily better. Threshold tuning and sparse count variability differ by population; new evaluation with hierarchical count predictive distributions and independent calibration needed.
- The designation-only baseline false-quarantine rate grows under this generator despite validation budget. Rates change over the later period and title changes are also a legitimate activity. This illustrates why validation calibration cannot guarantee future workload. Do not adjust thresholds on this test data and report a new confirmatory result.
- Legitimate restructure and fault transformation can overlap statistically. Family summaries are retained; generator does not implement exact matched counterfactuals, real plans or actual impact. The study cannot resolve intent from statistical evidence.
- Event-level transition surprise was assessed separately, not by assigning batch label to every event. Aggregate event results are in `aggregate-event-metrics.csv`. Raw surprise (not a calibrated probability) can flag rare transitions yet miss common wrong transitions. Event scoring does not implement graph, sequence, risk or contextual authorization.
- Preliminary run surfaced saturation; it was preserved and excluded from aggregates. Threshold search was then repaired for arbitrary real scores and computational complexity, and rate baseline renamed accurately. No tuning on test labels. All results nonetheless exploratory since seen by analyst; use a fresh preregistered test for subsequent model changes.

### Resource evidence (not load testing)

Observed whole offline process time in completed main runs was approximately 0.18 s (1k), 0.46-0.48 s (10k), and 3.22-3.36 s (100k), as recorded by `perf_counter` inside benchmark. Peak process RSS approximately 162, 166, and 205-206 MiB respectively (Linux ru_maxrss, includes Python/native libraries). These timings exclude interpreter/import startup before the run timer, do not represent a full employee snapshot scan, concurrent tenants, network, database, scoring per-batch latency or IGA effects, and are environment-specific. Full raw results preserve event totals and exact wall/RSS. One attempted 1M run returned a tool timeout with no result; see evidence/ATTEMPTED-1M.md. No claimed million-employee throughput. Further profiling, full snapshots, actual gate end-to-end latency, concurrency, storage and failover required.

## Safety unit tests

14 tests passed in the local environment: 9 gate tests (no predecision dispatch, same/different duplicate, distinct approval and lost-ack recovery after reopening SQLite, invalid, unavailable, order/rejection, tenant key namespace, role/CAS and immutability), 5 model/generator tests (determinism, known-fault training exclusion, no feature dependence on truth labels, conservative rank ties, threshold edge case). These exercise trusted local APIs and same SQLite mock sink, not authentication, real tenant isolation, actual SCIM semantics, distributed concurrency or arbitrary production failures. Tests do not prove absence of all bugs. No signed artifact, real impact simulation or formal verification.

## Unmeasured objectives and next steps

No actual supervised probability calibration, severity-weighted harmful-batch results, reviewer timing/usefulness, full hierarchy, dynamic population, real source snapshots, feature ablations beyond model/baseline comparison, independent real-world outcomes or security/load test. Full protocol defines them. First improve rank resolution and low-support abstention, train-serving parity, realistically difficult twin (including persistent faults, benign missing, variable onset and matched legitimate/error), perform prospective calibration and family/severity ablations with new unseen seeds and independently adjudicated data. Conduct authorized shadow and vendor sandbox before auto-release. Do not claim production validation based on these results.
