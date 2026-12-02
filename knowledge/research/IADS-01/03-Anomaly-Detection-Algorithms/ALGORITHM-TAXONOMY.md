# Algorithm taxonomy and comparative research matrix

This is a method inventory, not a selected stack. Complexity is approximate algorithmic reasoning under stated parameters, not benchmark measurements. n = training examples, d = feature dimension, e = events, k = category cells or neighbors as specified, w = history window, T = trees, ψ = subsample, C = neural forward/backward cost. Scores refer to engineered batch features unless explicitly categorical/graph/stream. Training on accepted reference and temporal split required for all. Published evidence summarized from inspected abstracts/metadata and documentation, not full-paper reproduction. Implementation leads must be pinned and audited; no candidate package installed merely to claim availability.

## A01 — Robust median / MAD

- **Foundation:** z=(x−median)/max(1.4826 MAD,ε); robust location/scale.
- **Inputs and assumptions:** Numeric counts, exposure-normalized residuals; comparable calendar strata; handle zeros/ties.
- **Training/inference complexity:** Exact sliding-window median O(w log w) naive or O(log w) update with heaps; per-batch O(d) scoring with precomputed stats.
- **Batch/stream, sparse/categorical and interpretability:** Batch and stream summaries; sparse categories via rates; easy expected/observed explanations.
- **Weaknesses, contamination and failures:** High breakdown for location under <50% contamination, not immunity to repeated corruption; MAD zero, multimodal calendar; joint deviations missed.
- **Evidence and implementation:** P28/P29; original baseline in fixture; L05 for statistical tooling. No HR validation.

## A02 — Binomial / beta-binomial / negative binomial

- **Foundation:** Model unique count given exposure; beta-binomial or NB for overdispersion; predictive tail probability.
- **Inputs and assumptions:** Count and exposure; covariates; count-generating assumptions, shared employee dependence.
- **Training/inference complexity:** GLM IRLS roughly O(iter n d² + iter d³); predict O(d); Bayesian inference cost model-dependent.
- **Batch/stream, sparse/categorical and interpretability:** Strong batch/online sufficient-statistic options; conditional count by attribute/cohort; transparent rates and intervals.
- **Weaknesses, contamination and failures:** Contaminated fit inflates mean/dispersion; zero inflation and structural zero; NB not bounded by exposure.
- **Evidence and implementation:** P28, P29 conceptual support; L05; specific distribution model proposed; no domain benchmark.

## A03 — Smoothed categorical transitions and distribution shift

- **Foundation:** Dirichlet-smoothed q(v given u,g), surprisal; JS/TV against historical transitions; compare rates and conditional counts.
- **Inputs and assumptions:** Native categories and aligned vocab; old/new values; group and exposure support.
- **Training/inference complexity:** O(e) counts per batch; O(k) comparisons over observed/support cells; storage O(k), potentially huge sparse transition table.
- **Batch/stream, sparse/categorical and interpretability:** Natural for categorical data; incremental sufficient stats, batch distribution comparison; top contributors explainable.
- **Weaknesses, contamination and failures:** Unseen values, rare benign transitions and smoothing; repeated corruption poisons counts; same marginals can hide joint shift.
- **Evidence and implementation:** P19/P20/P36 are related categorical research; specific baseline proposed; no measured domain evidence.

## A04 — Hierarchical probabilistic group models

- **Foundation:** Group-specific transition/rate parameters shrink toward population prior; posterior predictive batch probability.
- **Inputs and assumptions:** Group assignments and enough reliable data; conditional independence or explicit dependence; exposure.
- **Training/inference complexity:** Inference depends on model; conjugate updates O(e+k), iterative MCMC/VI potentially costly; predict per group O(k).
- **Batch/stream, sparse/categorical and interpretability:** Good for uneven/sparse cohorts, cold-start uncertainty and partial pooling; batch, some online forms.
- **Weaknesses, contamination and failures:** Wrong hierarchy or prior overshrinks rare groups, masks outliers; contaminated global pool spreads error; protect tenant privacy.
- **Evidence and implementation:** P17 hierarchical group anomalies; synthetic and astronomy evidence, not HR; custom probabilistic implementation candidate.

## A05 — Generalized subset scan

- **Foundation:** Maximize likelihood-ratio over record/cohort/attribute subsets, e.g. Poisson elevated-risk scan.
- **Inputs and assumptions:** Categorical groups and expected counts; scan statistic assumptions, predeclared search space.
- **Training/inference complexity:** Naive 2^g; additive LTSS sorts O(g log g) for suitable statistic; generalized multi-attribute search iterative, not guaranteed optimum.
- **Batch/stream, sparse/categorical and interpretability:** Batch collective anomaly detection; localizes affected cohorts; can scan rolling windows.
- **Weaknesses, contamination and failures:** Multiple testing, low cell support, overlapping groups, adaptive scan; corrupted expected counts; explain subset not cause.
- **Evidence and implementation:** P18 JMLR method, P17 conceptual; custom reference needed; no confirmed NullShift outcome.

## A06 — CUSUM / EWMA

- **Foundation:** CUSUM max(0,S+r−k); EWMA λr+(1−λ)z. Monitor persistent residual shift.
- **Inputs and assumptions:** Univariate or multivariate summaries; centered residuals and calibrated false-alarm process.
- **Training/inference complexity:** O(d) update/time/state, baseline fitting separate.
- **Batch/stream, sparse/categorical and interpretability:** Low-latency online monitoring; categorical via transition features; clear accumulated residual.
- **Weaknesses, contamination and failures:** Serial correlation, seasonality, shift type; baseline poisoning or reset hides persistent errors; false alarms from legitimate shift.
- **Evidence and implementation:** P29 NIST control-chart reference; L05 or custom; no direct HR validation.

## A07 — STL and seasonal residuals

- **Foundation:** y=T+S+R via locally weighted regression; score forecast residual with robust tail.
- **Inputs and assumptions:** Regular series, enough seasons; missing days explicitly handled; calendar change; not raw categories.
- **Training/inference complexity:** Implementation/window/iterations dependent, roughly O(n window iterations) naive; forecasting variant depends on fit.
- **Batch/stream, sparse/categorical and interpretability:** Daily aggregates; batch refit; use strictly past seasonal estimates for detection; clear seasonal/trend comparison.
- **Weaknesses, contamination and failures:** Two-sided decomposition on full test series leaks; abrupt reorg affects trend; sparse counts/annual seasonality need alternatives.
- **Evidence and implementation:** P28 FPP3; L05 STL; general forecasting methodology not domain evaluation.

## A08 — Bayesian online changepoint

- **Foundation:** Posterior run-length update with hazard and predictive density (P22).
- **Inputs and assumptions:** Temporal order, prior and likelihood for residuals/counts; data gaps handled.
- **Training/inference complexity:** Exact unpruned O(t) time/state per step (for constant-size sufficient stats); capped run length O(R).
- **Batch/stream, sparse/categorical and interpretability:** Streaming/batch replay; categorical with conjugate likelihood; explain posterior shift time and uncertainty.
- **Weaknesses, contamination and failures:** Hazard misspecified, noisy recurring regimes; change point does not imply bad change; contaminated update may legitimize drift.
- **Evidence and implementation:** P22 algorithm derivation; custom implementation to verify; no direct HR benchmark.

## A09 — Isolation Forest

- **Foundation:** Random feature/cut partitions; normalized expected path length score 2^(−E[h]/c(ψ)).
- **Inputs and assumptions:** Numeric feature summaries, subsampling; meaningful encoding, finite features.
- **Training/inference complexity:** T trees, sample ψ: expected fit O(Tψ log ψ), score O(T log ψ), memory O(Tψ); worst path can linear.
- **Batch/stream, sparse/categorical and interpretability:** Batch fit, fast inference; sparse summaries feasible; tree path/contributing feature perturbation; no raw ordinal categories.
- **Weaknesses, contamination and failures:** Anomaly clusters can be isolated less; axis bias, sparse high dimension and drift; repeated corrupt records contaminate forest.
- **Evidence and implementation:** P02, L03, L01; original paper and comparative P30; no HR evidence.

## A10 — Extended Isolation Forest

- **Foundation:** Random hyperplane splits; path-length isolation.
- **Inputs and assumptions:** Numeric scaling and projections; random split geometry.
- **Training/inference complexity:** Dense projections add O(d) per split/traversal; expected fit O(Tψ d log ψ), score O(T d log ψ).
- **Batch/stream, sparse/categorical and interpretability:** Batch multivariate; one-hot may be expensive; oblique paths less intuitive than counts.
- **Weaknesses, contamination and failures:** Projection mixing of sparse semantics, contamination and random variance; harder explanations.
- **Evidence and implementation:** P03 extends P02; confirm exact implementation/license before adoption.

## A11 — Local Outlier Factor

- **Foundation:** LOF compares mean neighbor local reachability density to point density.
- **Inputs and assumptions:** Meaningful distance; neighborhood size k; scale and categorical encoding; reference novelty semantics.
- **Training/inference complexity:** Naive distance fit O(n²d); query O(nd) plus neighbor retrieval; indexing depends on dimension; memory implementation-dependent.
- **Batch/stream, sparse/categorical and interpretability:** Local deviations in comparable regimes; typically batch/novelty, not naive online; show nearest reference cases.
- **Weaknesses, contamination and failures:** High-d distance concentration; anomalous dense cluster masked; tiny cohorts unstable; reference contamination; training scores != novelty scores.
- **Evidence and implementation:** P04, L03 LOF novelty mode, L01; P30/P32 comparison; no HR evidence.

## A12 — One-Class SVM

- **Foundation:** Optimize margin separating feature map from origin with slack parameter ν; kernel score.
- **Inputs and assumptions:** Scaled numerical vectors, kernel choice and ν; representative clean support.
- **Training/inference complexity:** Kernel matrix O(n²) memory, solver worst-case superquadratic/cubic; inference O(support vectors×d) for RBF.
- **Batch/stream, sparse/categorical and interpretability:** Moderate-sized batches; sparse embeddings possible; nonincremental standard form; boundary distance explanation weak.
- **Weaknesses, contamination and failures:** Gamma/ν sensitive, scale, drift, contamination; large training set cost; categorical encoding arbitrary risk.
- **Evidence and implementation:** P05, L03/L01; comparative P30/P32; no direct domain results.

## A13 — Robust covariance / MCD

- **Foundation:** Robust location/covariance from subset with minimum determinant; Mahalanobis (x−μ)ᵀΣ⁻¹(x−μ).
- **Inputs and assumptions:** Numeric approximately elliptical inliers, n>d and full-rank support.
- **Training/inference complexity:** Iterative FAST-MCD cost depends on subsets and iterations; covariance O(nd²), inverse O(d³), score O(d²).
- **Batch/stream, sparse/categorical and interpretability:** Batch low-dimensional correlated features; covariance contribution/whitened residuals.
- **Weaknesses, contamination and failures:** Singularity, multimodal normal, one-hot dependencies; breakdown depends on subset size; dense anomalies may evade.
- **Evidence and implementation:** P06, L03 EllipticEnvelope; no HR results.

## A14 — Random Cut Forest

- **Foundation:** Random cuts weighted by bounding box; displacement/influence of inserted point in forest.
- **Inputs and assumptions:** Numeric bounded sample, stream age/forgetting strategy.
- **Training/inference complexity:** Expected balanced tree operations O(T d log ψ); worst O(T d ψ); memory O(Tψd) depending on bounds/storage.
- **Batch/stream, sparse/categorical and interpretability:** Streaming, flexible batch replay, numeric categorical summaries; attribution via displacement/dimension variants.
- **Weaknesses, contamination and failures:** Recency/window and scaling, corrupted mass learned, duplicates affect structure; implementation score variants.
- **Evidence and implementation:** P07 streaming evaluation; candidate implementation/license not verified in this run.

## A15 — Half-Space Trees

- **Foundation:** Fixed random partition trees; anomaly from low reference node mass.
- **Inputs and assumptions:** Scaled bounded numerical features; reference and current mass windows.
- **Training/inference complexity:** T trees height h: initialization O(T2^h), memory O(T2^h), score/update O(Th).
- **Batch/stream, sparse/categorical and interpretability:** Online fixed memory with chosen depth; numeric category summaries; inspect low-mass paths.
- **Weaknesses, contamination and failures:** Bad ranges; very sparse high-d; bulk anomalies form mass; update on only accepted data.
- **Evidence and implementation:** P08, L18 River API; documented implementation; no HR benchmark.

## A16 — HBOS

- **Foundation:** Sum of negative log per-feature histogram density (with floors).
- **Inputs and assumptions:** Numeric bins or categorical mass; assumes marginal independence for joint approximation.
- **Training/inference complexity:** Fit histograms O(nd) fixed bins, quantile/sort variants O(dn log n); score O(d) fixed bins; memory O(db).
- **Batch/stream, sparse/categorical and interpretability:** Fast, easy attribution, sparse categorical frequencies; incremental histograms possible.
- **Weaknesses, contamination and failures:** Misses dependence-only anomalies, unseen categories/bin choice; poisoning density estimates.
- **Evidence and implementation:** P12, L01; reported comparative experiments on UCI in source notes, no domain evidence.

## A17 — ECOD / COPOD

- **Foundation:** Empirical tail probabilities; aggregate negative log tails, ECOD tail choice and COPOD copula-inspired marginal construction.
- **Inputs and assumptions:** Numeric meaningful ordered features, empirical distribution; ties/discrete and dependence.
- **Training/inference complexity:** Sort per feature O(dn log n) fit; rank queries O(d log n) with sorted reference; actual library may batch recompute.
- **Batch/stream, sparse/categorical and interpretability:** Good per-feature tail explanations; batch reference; quantile sketches for approximate streams; category features as rates.
- **Weaknesses, contamination and failures:** Correlated feature double-counting; no native arbitrary category order; calibration and contamination tail inflation.
- **Evidence and implementation:** P09/P10, L01; author-reported tabular comparisons; verify held-out inference semantics.

## A18 — Autoencoder / variational autoencoder

- **Foundation:** AE reconstruct x via latent representation; VAE optimize reconstruction + KL latent prior (ELBO); anomaly reconstruction/likelihood score.
- **Inputs and assumptions:** Enough trusted examples; mixed data need appropriate categorical likelihood/embedding; latent capacity control.
- **Training/inference complexity:** Fit O(epochs n C) where C forward/backward model cost; inference O(C), memory parameters/activations.
- **Batch/stream, sparse/categorical and interpretability:** Batch/mini-batch or carefully gated incremental; categorical reconstruction component attribution; latent explanations limited.
- **Weaknesses, contamination and failures:** Flexible models reconstruct corruption; posterior collapse, likelihood paradox, label/normal contamination; scarce histories.
- **Evidence and implementation:** P13 general review; PyOD L01 candidate API check; no standalone VAE paper or HR evaluation inspected.

## A19 — Deep SVDD / semi-supervised SAD

- **Foundation:** Learn φ(x) near fixed center c with squared distance and weight regularization; labeled anomalies penalized differently.
- **Inputs and assumptions:** Reliable features, adequate data, scarce labels carefully selected; architecture constraints.
- **Training/inference complexity:** Fit O(epochs n C), score O(C); retraining/incremental variants differ.
- **Batch/stream, sparse/categorical and interpretability:** Batch nonlinear boundary, possible category embeddings; distance and perturbation attribution.
- **Weaknesses, contamination and failures:** Representation collapse, contamination, label-selection bias and drift; opaque scores.
- **Evidence and implementation:** P11/P16 (image/other domains); implementation/pinned reference license not verified.

## A20 — LSTM sequence reconstruction / prediction

- **Foundation:** Reconstruct past windows or predict future with recurrent hidden state; score residual/negative log likelihood.
- **Inputs and assumptions:** Ordered dense or masked sequences; enough seasons; careful temporal split; mixed attribute summaries.
- **Training/inference complexity:** Per window length W roughly O(W h(h+d)), training times epochs windows, state memory O(h) inference plus window/model.
- **Batch/stream, sparse/categorical and interpretability:** Temporal context, streaming inference possible, delayed retraining; feature/time residuals explain.
- **Weaknesses, contamination and failures:** Short history, missing days, leakage, drift and ability to reconstruct anomalies; vanishing or long-range issues.
- **Evidence and implementation:** P14 multi-sensor evidence; no implementation/HR performance verified.

## A21 — Transformer time-series anomaly models

- **Foundation:** Attention over sequence; P15 compares learned associations to prior association structure plus reconstruction.
- **Inputs and assumptions:** Numeric multivariate windows, reliable temporal order, adequate training and calibration.
- **Training/inference complexity:** Standard dense attention O(W² h+Wh²) per layer, memory O(W²) attention; model-specific optimizations.
- **Batch/stream, sparse/categorical and interpretability:** Batch/stream windows with latency; feature/time saliency not causal; category summaries/embeddings.
- **Weaknesses, contamination and failures:** Overfit small history, high cost, contaminated learning, association discrepancy may reflect benign context; avoid point-adjusted leakage.
- **Evidence and implementation:** P15/L19; published benchmark reports, not reproduced; P31 evaluation cautions.

## A22 — Graph statistics / graph neural networks

- **Foundation:** Degree, cycles, orphan refs, edge transition surprise; GNN message-passing representation/reconstruction/link probability.
- **Inputs and assumptions:** Verified identity hierarchy and role relations, valid graph scope, typed directed edges, temporal snapshots.
- **Training/inference complexity:** Graph invariants O(V+E); message passing roughly O(L E h + L V h²) for typical sparse layers; training epochs and negative sampling extra.
- **Batch/stream, sparse/categorical and interpretability:** Batch structural features and incremental graph updates; GNN may capture cross-cohort structure; subgraph explanation.
- **Weaknesses, contamination and failures:** Missing external managers, benign restructuring, graph oversmoothing/heterophily, leakage of future edges, poisoning; protect tenant boundaries.
- **Evidence and implementation:** P21 survey; exact GNN algorithm and implementation not validated; deterministic graph checks proposed.

## A23 — Ensemble anomaly detection

- **Foundation:** Rank/quantile normalize detector scores; aggregate max/mean or trained combination; recalibrate final score.
- **Inputs and assumptions:** Comparable orientation, disjoint fit/calibration/test, diverse errors; labels needed for supervised weighting.
- **Training/inference complexity:** Sum component cost plus O(k) combination; calibration sort O(m log m).
- **Batch/stream, sparse/categorical and interpretability:** Batch or online if all components support updates; show detector contributions and disagreements.
- **Weaknesses, contamination and failures:** Correlated alarms, shared contamination, threshold search overfit, missing component; max increases multiplicity.
- **Evidence and implementation:** P33, P32, P30; custom composition using audited libraries; no HR evaluation.

## A24 — Probabilistic forecasting / prediction intervals

- **Foundation:** Fit conditional distribution of counts/rates given calendar/exposure; use predictive tails or interval miss.
- **Inputs and assumptions:** Time-series count data, calendar, stable/explicit drift and interval coverage; distribution assumptions.
- **Training/inference complexity:** Model dependent; GLM cost above, state-space Kalman O(state³) per time step dense; prediction cheap for small state.
- **Batch/stream, sparse/categorical and interpretability:** Batch daily, incremental state-space possible, interpretable expected count/interval; categorical rates separate.
- **Weaknesses, contamination and failures:** Underestimated dependence/dispersion; future-known covariates only; contamination and nonstationarity widen/misplace intervals.
- **Evidence and implementation:** P28/L05; no direct HR calibration evidence.

## A25 — Conformal anomaly detection

- **Foundation:** Rank test p=(1+# reference scores >= test score)/(m+1), separate fit and calibration.
- **Inputs and assumptions:** Exchangeable or justified weighted/dependence-aware reference scores; fixed score direction; sufficient m.
- **Training/inference complexity:** Calibration sort O(m log m); p query O(log m); storage O(m), model cost extra.
- **Batch/stream, sparse/categorical and interpretability:** Model-agnostic; batch and online with proper scheme, calibrated evidence not harm probability.
- **Weaknesses, contamination and failures:** Ties, tiny m, drift, serial correlation, multiple scans and adaptive reuse; bad calibration contaminates tail.
- **Evidence and implementation:** P25/P26; original rank baseline in fixture; assumptions not validated in domain.

## A26 — Temporal point process

- **Foundation:** Conditional intensity λ(t given history,mark); log likelihood sum log λ minus integrated intensity.
- **Inputs and assumptions:** Reliable event timestamps, event labels/marks and exposure; no identifiability from daily snapshots alone.
- **Training/inference complexity:** Poisson model O(e) likelihood; Hawkes naive O(e²), exponential kernel recursive O(e) for simple one-dimensional form; fit complexity varies.
- **Batch/stream, sparse/categorical and interpretability:** Fine-grained streaming or marked event counts; residual/intensity and mark likelihood explanations.
- **Weaknesses, contamination and failures:** Clock drift, batch arrivals mimic bursts, unobserved exposure, self-excitation misspecification and contamination.
- **Evidence and implementation:** P27 theoretical notes; implementation not verified; use only if timestamp contract supports it.

## A27 — ADWIN / distribution drift

- **Foundation:** Adaptive windows split and compare statistic means under concentration-bound criterion.
- **Inputs and assumptions:** Stream of bounded statistics or justified transform; monitored residual and reference policy.
- **Training/inference complexity:** Bucketed ADWIN implementation amortization/version dependent; compressed windows logarithmic storage in typical design; naive all splits O(w).
- **Batch/stream, sparse/categorical and interpretability:** Incremental drift monitor, categorical summaries, explanation by changed mean and segment.
- **Weaknesses, contamination and failures:** Not a corruption classifier, serial dependence, multiple streams; adapting automatically to fault normalizes it.
- **Evidence and implementation:** P23/L17/L02; drift paper and implementation docs; no HR results.

## Selection protocol
Start all comparisons at the same decision unit, using the same accepted snapshots, exposure, time cutoff and causal covariates. Compare against always-release/always-hold, fixed configured policy, robust calendar volume, transition/cohort and simple combination baselines. Measure operating-point precision/recall, reviewer burden, weighted harm and latency. Separate detection from deterministic contract checks and risk impact. Anomaly score calibration is required even when a library exposes `predict` labels. Evaluate contamination and drift independently. No assumption that complex models beat simple baselines.
