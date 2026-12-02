# Algorithm selection and challenger plan

S07/S14 support robust and persistence-oriented methods, S06/S08 document time-series systems, S09 motivates comparative evaluation, S10/S11 establish available novelty detection methods, S13 drift monitoring and S15 outlier calibration. These are domain-transfer hypotheses, not identity-specific empirical proof.

| Candidate | Appropriate detection | Strength / infrastructure | Weakness / decision |
|---|---|---|---|
| Count/rate seasonal median + MAD | Spikes and missing batches | Transparent, CPU, low effort | Zero MAD; sparse counts; calendar; required baseline, no universal raw thresholds |
| Binomial/beta-binomial, negative binomial with offset | Exposure changes and overdispersion | Predictive count intervals, explainable; fit hierarchical GLM | Independence/dispersion assumptions, sparse cohorts; recommended production statistical core |
| Poisson baseline | Low count, homogeneous rates | Easy log-likelihood | Variance=mean often wrong; diagnostic comparison only |
| STL/ETS/ARIMA or regression forecast | Regular seasonal signals | Predictable intervals; calendar covariates | Daily HR sparse, holidays/restructures; compare out-of-sample, not fit residuals |
| EWMA / CUSUM | Small persistent residual shift | State per cohort; interpretable cumulative evidence | Serial dependence, reset and tuning; separate drift detector |
| ADWIN / Page-Hinkley | Abrupt mean shift or concept drift | Online scalar state | Shift not fault; observed contamination; do not update champion from it |
| Isolation Forest | Correlations, rare joint feature vectors | Fast subsampled CPU forest, easy challenger | Limited normal modes and score ties, in-sample skew, no calibrated probability; useful pilot |
| LOF novelty | Local atypical groups | Local density, can discover multiple modes | Scale sensitivity, high dimensionality, kNN storage and serving, API distinction; benchmark only |
| One-class SVM | Complex low-dimensional normal boundary | Nonlinear boundary | Kernel scaling/tuning, feature scale sensitivity; small dataset challenger |
| Robust covariance/Mahalanobis | Correlated continuous residuals | Transparent directional diagnostics | Non-Gaussian mixed features, singular covariance; shrink covariance or use robust estimator |
| Categorical transition Dirichlet model | Rare old-to-new transitions and unseen category | Count tables, additive smoothing; inspect support | Drift, sparse high-cardinality keys, legitimate new codes; hierarchical smoothing |
| Jensen-Shannon / total variation | Distribution shifts | Bounded discrepancy, exact histograms | Low counts and multiple comparisons; compare to resampled reference |
| Markov / semi-Markov / transition graph | Reversal, rapid oscillation, unexpected sequence | Context/time and conditional transitions | Sparse sequence contexts, stale state; start with simple Markov counts |
| Graph rules + graph stats | Cycles, missing manager, abnormal in-degree, department crossings | DFS/union/degree stats, interpretable, O(V+E) validation | Legit matrix relationships and multiple reporting types; explicit graph semantics |
| GNN / graph embeddings | Complex relational interactions | Learns neighborhoods with sufficient graph history | Leakage across time/tenant, explainability, GPU/ops, label scarcity; deferred |
| Autoencoder/LSTM/Transformer/SR-CNN | Dense multivariate streams and complex sequences | Potential representation learning, S08 empirical result in metrics | Sparse daily data and overfit; reconstruction can accept corrupt patterns; no evidence here to justify GPU |
| Ensemble calibrated on held-out history | Diverse faults | Independent interpretable evidence and corroboration | Dependency, multiple testing, rank saturation; validate net utility, do not vote blindly |

## Recommended progression

1. Hard checks and seasonal robust/count baseline; compare rate-only and robust multifeature. This is already adaptive and explainable even without neural networks.
2. Fit a separate smoothed transition model and hierarchical expected rates. Add graph features and drift residuals. Candidate IF on compact feature vectors, not employee identifiers or raw arbitrary category integer codes. Use training-only encoders; feature vectors produced point-in-time.
3. Run ablations and held-out comparison. Select per-tenant detector configuration by risk-weighted recall at review capacity, not AP alone. Ensemble is a candidate, not automatically champion. The actual exploratory prototype benchmark demonstrates substantial variation and saturation in small calibration samples; it does not justify selecting a single universal champion.
4. If real verified labels mature, train calibrated supervised risk classifier separately (logistic / gradient-boosted trees with carefully constrained features). Use rare-event stratification, propensity-aware review sampling, and test calibration on deployment-like prevalence. Deep/graph models only after sufficient labeled or dense sequence data and material measured improvement over simpler methods.

## Pseudocode (production target)

```text
seal(batch, raw_hash, base_state, source_revision)
violations = validate_schema_scope_graph(batch, base_state)
if violations.hard: return INVALID
features = build_features(batch, as_of=base_state.time, history=verified_normal)
for scope in [tenant, cohort, transition, employee, window]:
    support = historical_support(scope, calendar, exposure)
    raw[scope] = detector_bank.score(features, pinned_model, support)
    tail[scope] = calibrated_tail(raw[scope], context, heldout_reference)
A, U = joint_calibrate_and_assess_support(tail, evidence_quality)
impact = dry_run_access_policy(batch, pinned_policy, current_target_version)
return signed_assessment(A, U, impact, top_reasons, violations, all_hashes)
```

No score path can release a batch; policy is a separate transaction. See ML design for math and monitoring. See actual evidence for the intentionally limited runnable baseline. Missing candidates (hierarchical GLM, graph and sequence detectors) are specifications for subsequent development, not implemented or benchmarked here.
