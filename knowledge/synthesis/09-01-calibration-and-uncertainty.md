## 9. Score Calibration, Explainability and Impact Assessment

### 9.1 Calibration and uncertainty

Keep five concepts separate:

- **Raw anomaly score** `s_j`: detector-specific magnitude, with documented direction and units.
- **Empirical extremeness**: rank relative to a held-out, comparable verified-normal reference; does not imply a probability of fault.
- **Statistical confidence/support**: reference sample size, temporal coverage, model fit/predictive interval, validation and assumptions, regime novelty. An interval for a false-hold rate is not confidence an individual batch is corrupt.
- **Probability of corruption**: a conditional probability requiring representative labeled outcomes, validated calibration and class prevalence; unavailable from current research.
- **Operational risk**: predicted effect severity and policy exposure together with uncertainty and governance conditions. Use scenario bounds or vectors, not an invented universal weighted probability.

Given high-is-extreme detector score `s` and fixed reference `s_1,...,s_m`, use a conservative upper empirical tail rank

\[
\hat p(s)=\frac{1+\sum_{i=1}^m\mathbf 1[s_i\ge s]}{m+1},\quad a(s)=1-\hat p(s).
\]

The smallest attainable tail is `1/(m+1)`, including when `s` is above all reference observations. This is the complement of suite B's strictly-smaller rank. Ties use `>=` in the tail, avoiding artificially optimistic ranks. A 50-batch reference resolves only about 1.96 percentage points; 120 resolves about 0.83 percentage points. For a tail threshold of 0.01, at least 99 reference observations are necessary for any value to reach it, not sufficient for stable estimation. For 0.001, at least 999 are necessary. In short daily series, multi-context splits worsen support. Retain raw scores, signed deviations and novelty flags even beyond reference maximum; do not artificially break ties using labels or infer ordering from rounded ranks. Empirical ranks are conditional diagnostics, not distribution-free validity unless exchangeability or other required assumptions actually hold.

Construct chronological partitions for model fitting, score calibration, policy development and locked test, with additional independent calibration for a fused statistic when required. A clean reference must be independently verified, not only accepted by the previous model. Condition calibration on tenant/source, compatible mapping, meaningful calendar regime and relevant exposure; partial pooling or a parent calibration is allowed only if validated for the target scope and explicitly marked. Reference is versioned and immutable, with score distribution, tie count, effective support, context bounds and fit cutoff. Report uncertainty when daily autocorrelation, sparse cohorts or season changes break calibration assumptions. Use temporal block/episode validation and prospective observed false-flag rates. If changing score pipeline or model changes distribution, recalibrate from eligible data, not test results.

When scanning many features, cohorts, detectors and windows, the maximum across them is a new statistic. Independent per-feature thresholding inflates the overall false-flag rate; for illustration, 20 independent 5% flags give `1-(0.95)^20 ≈ 64%` probability of any flag (actual dependence differs). A conservative Bonferroni rule can control a prespecified family under valid individual tests; FDR control may serve exploratory contributor localization, not a substitute for joint release calibration. Prefer replaying the full fixed detector/scan/policy bank on an independent reference to estimate its combined burden. Development policy selection and final calibration are separate; report conditional subgroups and rare high-impact coverage rather than optimizing only a global average.

**Abstention policy:** cold start, low-support calibration, missing feature context, unseen schema/mapping regime, detector exceptions, stale model, high out-of-distribution distance, incompatible cohort or no feasible development operating point produce explicit `UNKNOWN/ABSTAIN`, never a default low score. Hard validations still run. For a new tenant, start shadow and review mode with configured governance bounds, parent baselines only where authorized and validated, and conservative exposure/policy limits. Allow tightly defined low-impact auto-release only after risk-owner approval and tested support; not from synthetic calibration alone. No automatic learning from quarantined data.

