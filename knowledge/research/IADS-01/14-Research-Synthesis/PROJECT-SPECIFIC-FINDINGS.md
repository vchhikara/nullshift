# Project-specific findings and falsifiable hypotheses

**F1 (strong conceptual evidence):** The decision unit must be collective batch and cohort, not only employee record. P01/P17/P18 establish the rationale. Falsify the usefulness of aggregate modeling by comparing against record-score aggregation on identical synthetic and authorized production replay.

**F2 (verified product precedent):** I02/I05/I06/I07 show configured safeguards and administrative quarantine/resolution in actual IGA/IAM workflows. This validates the operational pattern, not ML superiority. Compare against organization-specific fixed count/percentage policies as baselines, including a no-gate/always-hold comparator; deterministic critical controls remain mandatory regardless of model.

**F3 (inference):** Marginal count, transition distribution, cohort concentration and multi-attribute correlation are complementary signals. Test corrupt batches that preserve overall count/marginals, benign reorgs with matching volumes, and correlated cascades. No detector can distinguish observationally identical authorized and unauthorized changes without additional provenance.

**F4 (mathematical):** Calibrate within comparable populations; p-value rank is not probability of corruption or authorization risk (P25/P26). Sparse history limits resolution; legitimate drift and serial correlation compromise assumptions. Report evidence support and abstention; use calibrated probabilities only after validation with independent labeled outcomes.

**F5 (security/operations):** Score cannot be the only release authority. Quarantine before irreversible writes; persist raw and last accepted version separately, bind review to batch hash and policy version; reconcile target side effects. E01/E05/E02 support the conditional reliability mechanisms. Protect critical leaver workflows and evaluate continuity cost.

**F6 (hypothesis):** Calendar-conditioned robust count and categorical models may outperform complex deep models when daily tenant histories are short; deep and graph candidates may add value with longer histories and structured relationships. Test against P30/P31 methodology rather than adopting a benchmark winner.

**F7 (hypothesis):** Training only on verified normal batches plus delayed reference updates and anchored validation reduces poisoning risk, but can introduce selection bias and slow adaptation. Test controlled legitimate regime transitions and gradual corruption, with explicit reviewer labels and random audits.

**F8 (verified gap):** Examined dataset resources have indirect value but no confirmed longitudinal HR-to-IGA upstream failure corpus with real entitlement impact labels. Synthetic data can test correctness and comparative behavior, not validate real incident detection. Obtain authorized de-identified event history, change tickets and reconciliation outcomes if possible. Do not acquire employee records without permission.

## Candidate research tracks, not selected architecture
A. Statistical baseline: count model + transitions + calibrated residuals; strong auditability, uncertain interaction detection. B. Feature-level shallow ensemble: broader nonlinear detection, more tuning/calibration and attribution overhead. C. Streaming/change-point model: useful when arrivals and drift matter; state, contamination and timestamp complexity. D. Graph or temporal deep model: may capture structured/sequence effects; needs enough verified data, higher complexity and stronger evaluation. E. Hybrid risk gate: separates integrity, anomaly evidence, impact and human authority; orthogonal to detector selection. Compare all on identical information and safety invariants, quantify cost and uncertainty before choosing.

## Enterprise workload questions
Measure n identities, n change events, attr vocabulary, tenants, skew and batch rates. One-pass aggregation O(events×attributes examined) with bounded categorical summaries; exact high-cardinality transitions may grow with support. Store only necessary histories and cap approved features without hiding rare critical transitions. Profile memory, throughput, queue wait, score latency and downstream fan-out under realistic skew and data volume; verify tenant isolation and restore/replay. No enterprise-scale measurements made in this run.
