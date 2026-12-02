### 15.4 Metrics and uncertainty

For independent adjudicated fault-positive/negative batch days, `precision=TP/(TP+FP)`, `recall=TP/(TP+FN)`, `false flag rate=FP/(FP+TN)`. Undefined denominators are NA, not zero. AP integrates precision over recall increments at score thresholds; trapezoidal PR-AUC uses a different interpolation, and class prevalence is the no-tool precision baseline. Report both only with consistent definitions; ROC-AUC is supplementary and can conceal rare-event burden. Preserve raw score/threshold and calibrated rank; ranking does not establish policy quality. Report abstentions as their own outcome and evaluate their operational hold consequences rather than discard difficult cases.

| Dimension | Required measurement |
|---|---|
| Batch classification | TP/FP/FN/TN, precision, recall, AP, PR-AUC, ordinary and exceptional false-flag/hold rates, calibration support and tie/saturation; report fault and mandatory-hold labels separately. |
| Event and cohort | Event localization precision/recall/AP with genuine event truth, affected cohort detection and localization accuracy, critical minority coverage; no broadcast batch labels. |
| Episode | Incident/episode recall, first detection delay from defined start, censor never-detected cases, time until corrected/released, missed cumulative harmful effects before intervention. Report day-level as well as episode-level. |
| Severity and risk | Number and severity of missed dangerous batches, grant/revoke and privileged-effect counts, severity-weighted recall `sum_{caught faults} w_i / sum_{all faults} w_i` for predeclared severity definitions; separately report each critical class to avoid hiding rare catastrophic misses in weights. |
| Governance | Unauthorized effects before release (target and IGA), inappropriate release/rejection, correct review/quorum, stale approval refusal, invalid/completeness holds, exact payload publication, actual held batches and time, expected legitimate onboarding/revocation delay, emergency path usage. |
| Calibration | Empirical held fraction vs reference threshold over adjudicated prospective normal blocks, subgroup reliability and support, tail resolution, drift and abstention; for a future probability model, Brier/log loss and reliability diagrams with representative labels. Do not assess rank as calibrated probability. |
| Review | Review count per tenant/week, ordinary vs planned vs technical holds, reviewer time median/p95, backlog/age, decision correctness against independent evidence, source-owner waiting time separately, explanation usefulness and fidelity to exact injected evidence. |
| Impact | Predicted vs actual attributable effect set precision/recall/Jaccard, per-type count error and unknown-coverage rate, extra/missing privileged effects and cascades, target policy freshness failures. Include incomplete policy cases rather than treat unknown as zero. |
| Reliability and scale | Source retrieval, seal, diff, feature, score, impact, authority queue/transaction, publication, target reconciliation latency distributions separately; throughput, bytes, CPU/RSS, I/O, storage growth, contention, failure and recovery outcomes under declared workload. |

Use paired comparison on the same tenants, seeds and episodes, with tenant/episode/block resampling or hierarchical intervals reflecting dependence; do not treat all correlated rows/days as independent Bernoulli trials. Report raw counts and interval methodology, effective sample limitations, across-tenant spread and worst relevant safety classes. At small independent samples use appropriate exact binomial/Wilson intervals where assumptions justified; for time-correlated data use block/cluster inference or report descriptive counts only. For zero failures among `n` independent trials the exact one-sided 95% upper bound is `1-0.05^(1/n) ≈ 3/n`; about 299 independent normal batches with no false holds are required for a 1% upper bound. Repeated daily scenarios and many employees within one batch do not provide independent batches. This also applies to zero unauthorized effects in a finite suite: strong evidence of exercised invariants, not proof of zero future incidents.

Rare prevalence is decisive. For recall `r`, false-positive rate `f`, and prevalence `π`,

\[
P(\mathrm{fault}\mid\mathrm{flag})=\frac{r\pi}{r\pi+f(1-\pi)}.
\]

At hypothetical 0.1% prevalence, 95% recall and 1% FPR, precision ≈8.7%. Among 10,000 batches this corresponds to expected 9.5 true flags and 99.9 false flags, under stable assumed rates. Neither prevalence nor performance is a measured field value. Expected review work is approximately `number of batches × [rπ + f(1-π)] × mean review minutes`, plus mandatory/technical holds and exceptional review workflows. Track uncertainty in prevalence and costs and vary sensitivity. Optimize policy against explicit risk tolerance and staffing, not just AP or generic 95% accuracy. The correct high-impact action may be review even when fault probability is low; never equate a review decision with asserting an employee or HR system is malicious.

