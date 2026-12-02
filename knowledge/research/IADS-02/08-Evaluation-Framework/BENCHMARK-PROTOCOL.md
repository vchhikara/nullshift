# Benchmark and validation protocol

## Study questions and controls

Primary operational question: at the same reviewer capacity and governance policy, which detector reduces missed dangerous batches, without unacceptable delay to legitimate HR changes? Secondary: event-level localization, calibration and explanation usefulness; end-to-end correctness and resource consumption. Pre-register scenario distributions, severity, seeds, model family/parameters, split, threshold selection and acceptance targets before an untouched confirmatory test. Synthetic generator is a development instrument, not an estimate of real prevalence or error processes.

### Temporal separation

For the exploratory reference, 420 consecutive synthetic days; train 0-159 verified normal, cal1 160-209 normal, cal2 210-259 normal (for fusion), validation 260-319 with faults, untouched relative to parameter fitting test 320-419. Feature transition model and detector fitted before calibration; raw scoring uses no labels; policy threshold chosen on validation only (except the initial exploratory study was inspected, see notes). Threshold maximizes detected faults subject to <=10% false-quarantine rate on validation, tie-break fewer false flags then higher threshold; this is an illustrative capacity constraint, not a production criterion. Threshold may choose no reviews and validation-to-test drift can exceed budget. Separate event-level threshold. Do not choose champion from these same test runs and claim confirmatory performance. Freeze new configurations and hold back different seeds, onset patterns, severity and structural regimes for next experiment. Use rolling-origin train/cal/validation/test folds, not random row split; group episodes and cross-boundary near-duplicate batches; gap enough to avoid sliding-window leakage. Preserve label availability timestamp; no future intent/corrections in scoring. For training feature construction, use pre-fit transform on separate training segment or chronological out-of-fold features to mitigate in-sample skew.

## Evaluation matrix

| Axis | Conditions |
|---|---|
| Population | 1k, 10k, 100k, 1M illustrative; add varying cohorts, source/tenant count; full vs sparse snapshot separately |
| Seeds | reference 41,72,103; next confirmatory seeds and unseen scenario distributions predeclared |
| Base rates | sparse, moderate, high; varying exposure, holiday/pay-cycle, trend, abrupt legitimate shifts |
| Severity | affected fraction and absolute count, criticality, spread across scopes, small quiet faults, 1k change example |
| Fault family | all twin scenarios, mixed and matched indistinguishable planned/error, gradual/persistent, previously unseen category |
| Label availability | known clean, contamination 0/1/5/10% in training as stress only, delayed labels, uncertain outcome, selective reviewer bias |
| Models | designation rate; robust multifeature; count GLM; transition; IF; graph/statistics; drift; ensemble; optional LOF/deep/graph if justified |
| Ablations | remove exposure, calendar, hierarchy/cohort, transitions, cochanges, impact and drift one at a time; model-only vs policy-only vs combined; compare identical data and review capacity |
| Resilience | missing pages, retry/replay, sequence gap, concurrent releases, stale model/policy, IGA timeout/partial failure, crash before/after commit, poisoned feedback |

## Metrics

Evaluate batch and event separately. Batch truth positive if any corrupt candidate event for integrity task; also report harmful-batch positive if independently simulated/verified unacceptable access impact. Mixed batches require event-level ground truth. Precision=TP/(TP+FP), recall=TP/(TP+FN), FPR=FP/(FP+TN), FNR=FN/(FN+TP), review fraction=(TP+FP)/all batches, false quarantine rate on verified legitimate batches. Define undefined denominator as NA, not zero. PR-AUC (trapezoidal) and AP (step-integrated precision by recall) separate; report prevalence and ROC only as secondary (S16). Missed dangerous batches, severity-weighted recall=sum impact weights of detected harmful batches/sum harmful weights (weights pre-defined from access-policy simulation, not tuned on test). Severity-weighted false release loss with policy and revocation delay; measure legitimate batch held hours, people impacted and time-critical revocation latency. For gradual episode record first detectable observation -> first flagged day; censored if missed, no averaging only detected. Avoid point adjustment that gives credit for all days if one hit. Report family/cohort/tenant/scope distributions and worst-case critical misses.

Rank calibration: empirical normal-tail exceedance at intended review budgets by time/context; coverage plots and drift. If supervised probabilities are available, Brier score, log loss, reliability curves with bin counts and confidence intervals; no Brier claim for tail ranks. Measure false quarantine per business day and reviewer workload: cases/day, records inspected, median review time and backlog percentiles. Explanation study: blinded randomized comparison of explanation vs no explanation with authorized reviewers; task accuracy, decision time, ability to identify offending transition, confidence calibration; record disagreement and independent adjudication. Do not conflate reviewer approval with actual correctness.

### Statistical rigor

Use episode/time-block bootstrap or repeated independent synthetic tenants/seeds, not IID employee rows; report paired differences and uncertainty, with multiple-comparison plan. Avoid selecting only easy anomalies, hiding failed runs or cherry-picking model; report confusion matrix, support and prevalence in each stratum. Synthetic interval only conditional on generator. For field precision estimate independent truth on random stratified auto-pass and quarantined batches; propensity-aware weighting if review sampling known. Report uncertain/disputed separately and sensitivity bounds. Estimate rare-event miss rates using adequate exposure: with zero misses in n independent harmful cases, approximate one-sided 95% upper bound 3/n; correlation reduces effective n. Do not claim rare-event safety from a few tests.

### Systems benchmark

Measure full snapshot scan separately from sparse delta simulation. Define hardware, CPU limits, storage, network, DB versions, dependency locks, payload size/compression, concurrent tenants and source/target quotas. Record records/sec and batches/sec per stage, queue depth, p50/p95/p99 ingest-to-seal/assessment/release/reconciliation, CPU, peak RSS, disk, DB I/O, recovery latency and duplicate effects. Use steady-state, burst, cold and warm caches, backpressure, restart and failure injection. Correctness oracle compares actual remote effects and complete audit/outbox ledger; not merely HTTP success. At 1M, benchmark partitioned generator and streaming features, full snapshot I/O, large legitimate/fault batch and IGA mock rate-limit; actual tenant-specific requirements may be smaller. No actual 1M run result is available in this package.

### Acceptance gates (proposed, owner to approve)

- Unit/property/integration/fault tests: no dispatch without valid pinned authorization; no duplicate effect when idempotency supported; no silently missing operation; every uncertain result remains held and reconciled. All hard invalid cases held. Reconcile before cursor advances. Confirm least privilege, tenant isolation, audit completeness and restore.
- Statistical: choose acceptable upper confidence bound on critical misses and false quarantine at review capacity with business owners; demonstrate superiority or non-inferiority vs baseline on independent temporal data, per family. No universal numerical target proposed without harm/workload evidence.
- Real-world validation: authorized shadow historical replay and prospective pilot, confirmed source truth/change tickets, policy impact/readback, random review of passes, reviewer workflow study, risk approval and rollback drill. Synthetic alone can test code, controlled coverage, invariants, scaling shapes and known scenarios, not operational false positives, intent, policy effects or production capacity.
