### 15.3 Baselines and ablations

| Baseline/candidate | Fair comparison |
|---|---|
| Always release and always hold | Trivial lower/upper review policies; not secure deployment modes. Demonstrate prevalence and error extremes. |
| Tuned fixed count and percentage safeguards | Select thresholds on development using same false-hold budget; include per-attribute, scope/cohort and impact limits; mimic source/lifecycle guard patterns without claiming vendor equivalence. Include separate upper/lower checks where meaningful. |
| Calendar-conditioned volume | Robust conditional counts/rates and empirical quantiles; fit exposure and calendar using training only, strong adaptive baseline. |
| Multifeature robust and conditional count models | Same exact feature availability and standardized residuals, beta-binomial/NB predictive scores, cohort scans; compare at common development workload. |
| Categorical transition/distribution bank | Smoothed contextual probabilities, novelty, JS/TV, companion-field and cohort changes; event localization and batch summaries. |
| Sequential monitoring | CUSUM/EWMA/rolling residuals, frozen anchor; compare isolated daily bank versus same bank plus sequence. |
| Isolation Forest and selected challengers | Same numeric summaries, valid calibration, development-tuned parameters; no test optimization. Compare IF on raw features vs conditional residuals where predeclared. |
| Joint detector | Prespecified fusion or policy OR with independently calibrated complete statistic; verify marginal contribution of each channel, including IF, sequential and graph evidence. |
| Full preventive policy | Add deterministic integrity, impact, uncertainty, authorization and delivery gate. Compare with fixed policy guard using equivalent source/impact evidence. Evaluate actual unauthorized effects and legitimate delay, not just detector recall. |

Ablations remove one family at a time (calendar/exposure, cohort, categorical, cross-attribute, graph, sequential, IF) and test calibration-reference size, pooling strength, floor, feature cardinality, training contamination, incident prevalence and severity. Treat deterministic gates as mandatory in deployed policy; ablation is an offline evaluation, never disable safety controls in real integration to inflate model results. Compare at the same prespecified development false-hold budget, or at equal achieved review burden using full locked curves with no post hoc deployment threshold claim. Report per-tenant and per-family performance, severity coverage and case counts, not only pooled metrics. Distinguish AP from trapezoidal PR-AUC and report the scoring direction/tie treatment. Avoid temporal point adjustment that credits all episode days after one hit.

