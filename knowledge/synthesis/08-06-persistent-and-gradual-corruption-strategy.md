### 8.6 Persistent and gradual corruption strategy

Daily score-only models cannot reliably detect small systematic shifts. Maintain a frozen long reference and a short *diagnostic* window independently of the training lifecycle. For a signed residual `z_k` of conditional designation change count/rate (or a transition/cohort residual), monitor two one-sided CUSUMs:

\[
G_k^+=\max(0,G_{k-1}^++z_k-\kappa),\quad
G_k^-=\max(0,G_{k-1}^- -z_k-\kappa).
\]

Alarm when either exceeds a context-calibrated `h`, with `κ` chosen for the shift size of practical concern; use empirical run lengths and delay under correlated histories, not independent Gaussian chart constants without validation. EWMA `M_k = λ z_k+(1-λ)M_{k-1}` supplies another interpretable diagnostic for smaller shifts. Retain rolling 7-, 30- and longer source-cadence windows as candidate windows, chosen prospectively, with exposure-weighted cumulative expected and observed counts, total unique affected identities, repeated destination share, missing/late metrics and graph-change evidence. Avoid summing rates across variable exposure without weighting; avoid counting repeat reports as distinct affected people. Monitor event-time and source sequence, not ingestion wall-clock alone. Maintain separate observed-candidate and verified-approved history series so quarantine does not erase evidence of a persistent bad upstream stream.

For cumulative state anomalies, compare the evolving observed graph/category distribution and the proposed approved-state delta to a pinned verified anchor and to a legitimate planned-change trajectory if present. Track repeated wrong-but-valid transitions and suspicious cumulative subtree movements. Graph relationship drift can manifest with stable daily volume; use rolling edge changes and changes in manager outdegree/subtree distribution, plus exact structural validation each batch.

A detected change point means a potential new regime, not truth. Freeze automatic adaptation and require independent adjudication when a persistent alarm arises. Do not allow a sliding window to replace a trusted baseline simply because the latest observations persist. On an authorized legitimate regime change, maintain old and new candidate references in shadow, collect independent clean evidence and compare residual rates and safety performance before promotion. Missing sequence, long gap and source mapping changes invalidate relevant sequential state or enter explicit reset/recalibration after review; record resets and checkpoint state by model version. Sequential observations are dependent; jointly calibrate multiple windows/cohorts to a tenant-level review budget. Evaluate episode-level detection delay, false alarms between episodes, missed harmful effects before detection and duration of unresolved holds. These mechanisms are proposed remedies for the actual benchmark failures; their performance is unmeasured until fresh persistent-state experiments.

