# Source notes: Anomaly Detection Algorithms

Original research notes based on observed abstracts, metadata, repository pages or official documentation, not a claim of full-text peer review. IDs resolve in the [source registry](../15-Source-Registry/SOURCE-REGISTRY.csv).

## P02 — Isolation Forest

Liu; Ting; Zhou · 2008 · [10.1109/ICDM.2008.17](https://doi.org/10.1109/ICDM.2008.17)

**Evidence:** metadata/abstract. **Relevance:** Isolation through random partitioning and short expected paths; candidate for engineered batch features. **Limitations:** Sparse high-cardinality categories require representation; not a causal explanation. **Rights:** Publisher copyright; citation only.

## P03 — Extended Isolation Forest

Hariri; Carrasco Kind; Brunner · 2018 preprint · [arXiv:1811.02141](https://arxiv.org/abs/1811.02141)

**Evidence:** abstract. **Relevance:** Hyperplane rather than axis-aligned cuts address geometric artifacts of standard isolation forests. **Limitations:** Numeric representation needed; no identity-batch validation. **Rights:** Preprint available; redistribution license not verified.

## P04 — LOF: Identifying Density-Based Local Outliers

Breunig; Kriegel; Ng; Sander · 2000 · [10.1145/342009.335388](https://dblp.org/rec/conf/sigmod/BreunigKNS00.html)

**Evidence:** metadata. **Relevance:** Local density comparison helps detect unusual batches among comparable operating regimes. **Limitations:** Distance concentration; neighborhood choice and local contamination matter. **Rights:** Publisher copyright; citation only.

## P05 — Estimating the Support of a High-Dimensional Distribution

Scholkopf; Platt; Shawe-Taylor; Smola; Williamson · 2001 · [10.1162/089976601750264965](https://doi.org/10.1162/089976601750264965)

**Evidence:** metadata/abstract. **Relevance:** One-class support estimation using kernels; compare against nonparametric isolation. **Limitations:** Kernel scaling and sensitivity to nu/gamma; category representation. **Rights:** Publisher rights not verified; citation only.

## P06 — A Fast Algorithm for the Minimum Covariance Determinant Estimator

Rousseeuw; Van Driessen · 1999 · [10.1080/00401706.1999.10485670](https://doi.org/10.1080/00401706.1999.10485670)

**Evidence:** metadata/abstract. **Relevance:** Robust location and covariance support multivariate distance under contamination. **Limitations:** Elliptical inliers; singular covariance for sparse/high-dimensional counts. **Rights:** Publisher rights not verified; citation only.

## P07 — Robust Random Cut Forest Based Anomaly Detection on Streams

Guha; Mishra; Roy; Schrijvers · 2016 · [PMLR 48:2712-2721](https://proceedings.mlr.press/v48/guha16.html)

**Evidence:** abstract. **Relevance:** Streaming randomized tree sketch; anomaly based on influence/displacement. **Limitations:** Memory/sampling policy and feature scaling affect interpretation; PDF acquisition failed. **Rights:** Open reading; redistribution license not verified.

## P08 — Fast Anomaly Detection for Streaming Data

Tan; Ting; Liu · 2011 · [10.5591/978-1-57735-516-8/IJCAI11-254](https://ijcai.org/proceedings/2011/254)

**Evidence:** abstract. **Relevance:** Half-Space Trees use fixed random partitions and evolving mass counts. **Limitations:** Feature ranges and window/reference updates matter; avoid learning corrupted batches. **Rights:** Open reading; redistribution not verified.

## P09 — ECOD: Unsupervised Outlier Detection Using Empirical Cumulative Distribution Functions

Li et al. · 2022 · [arXiv:2201.00382](https://arxiv.org/abs/2201.00382)

**Evidence:** abstract. **Relevance:** Empirical tail scores, interpretable feature-level contributions; authors report comparison across 30 datasets and 11 baselines. **Limitations:** Dependence and discrete ties; not direct HR evidence. **Rights:** Preprint; redistribution not verified.

## P10 — COPOD: Copula-Based Outlier Detection

Li; Zhao; Botta; Ionescu; Hu · 2020 · [10.1109/ICDM50108.2020.00135](https://arxiv.org/abs/2009.09463)

**Evidence:** abstract. **Relevance:** Empirical marginal tail probabilities and aggregation; useful interpretable baseline. **Limitations:** Does not fully estimate arbitrary dependence; categorical order must be meaningful. **Rights:** Preprint; redistribution not verified.

## P11 — Deep One-Class Classification

Ruff et al. · 2018 · [PMLR 80:4393-4402](https://proceedings.mlr.press/v80/ruff18a.html)

**Evidence:** abstract. **Relevance:** Deep SVDD learns embeddings concentrated near a center. **Limitations:** Representation collapse, data and tuning needs; image benchmarks not HR. **Rights:** Open reading; redistribution not verified.

## P12 — HBOS: Histogram-based Outlier Score

Goldstein; Dengel · 2012 · [DFKI publication 6431](https://www.dfki.de/en/web/research/projects-and-publications/publication/6431)

**Evidence:** abstract. **Relevance:** Density product via per-feature histograms; cheap and decomposable. **Limitations:** Marginal independence, binning and unseen values; weak dependence detection. **Rights:** Rights not verified.

## P14 — LSTM-based Encoder-Decoder for Multi-sensor Anomaly Detection

Malhotra et al. · 2016 · [arXiv:1607.00148](https://arxiv.org/abs/1607.00148)

**Evidence:** abstract. **Relevance:** Sequence reconstruction errors across multivariate sensors. **Limitations:** Daily HR batches are sparse and calendar-dependent; data requirements and error calibration. **Rights:** Preprint; redistribution not verified.

## P15 — Anomaly Transformer: Time Series Anomaly Detection with Association Discrepancy

Xu; Wu; Wang; Long · 2021 preprint; ICLR 2022 · [arXiv:2110.02642](https://arxiv.org/abs/2110.02642)

**Evidence:** abstract. **Relevance:** Attention-based association discrepancy; compare on sequences if justified. **Limitations:** Attention cost, windowing, threshold protocol, no direct transfer evidence. **Rights:** Preprint; redistribution not verified.

## P16 — Deep Semi-Supervised Anomaly Detection

Ruff et al. · 2020 · [ICLR 2020](https://mlanthology.org/iclr/2020/ruff2020iclr-deep/)

**Evidence:** bibliographic record. **Relevance:** Uses sparse labeled anomalies and unlabeled records; potentially relevant reviewer labels. **Limitations:** Selection-biased, delayed or incorrect labels; no direct identity evidence. **Rights:** Rights not verified.

## P18 — Fast Generalized Subset Scan for Anomalous Pattern Detection

McFowland III; Speakman; Neill · 2013 · [JMLR 14](https://jmlr.csail.mit.edu/papers/v14/mcfowland13a.html)

**Evidence:** abstract. **Relevance:** Searches anomalous subsets of records and attribute values; useful for concentrated corruption. **Limitations:** Multiple testing, null model and scan assumptions; correlated cohorts. **Rights:** Open reading; redistribution not verified.

## P19 — An Optimization Model for Outlier Detection in Categorical Data

He; Xu; Deng · 2005 · [arXiv:cs/0503081](https://arxiv.org/abs/cs/0503081)

**Evidence:** abstract. **Relevance:** Native categorical optimization rather than arbitrary integer encoding. **Limitations:** Combinatorial optimization and approximate search; record-level not necessarily batch-level. **Rights:** Preprint; redistribution not verified.

## P20 — FP-Outlier: Frequent Pattern Based Outlier Detection

He; Xu; Huang; Deng · 2005 · [ComSIS publication](https://www.comsis.org/archive.php?show=pprnnn-2106)

**Evidence:** abstract. **Relevance:** Rare categorical co-occurrence patterns can flag unexpected transitions. **Limitations:** Rare valid employees and new categories; itemset explosion. **Rights:** Rights not verified.

## P33 — Ensembles for unsupervised outlier detection: challenges and research questions

Zimek; Campello; Sander · 2014 · [10.1145/2594473.2594476](https://doi.org/10.1145/2594473.2594476)

**Evidence:** metadata/abstract. **Relevance:** Score diversity, normalization, ensemble selection questions. **Limitations:** Ensembles of correlated weak detectors may not improve decisions. **Rights:** Publisher copyright; citation only.

## P36 — Surprisal-based algorithm for detecting anomalies in categorical data

Author metadata not confirmed · 2025 · [PII S2666764925000050](https://www.sciencedirect.com/science/article/pii/S2666764925000050)

**Evidence:** search excerpt only. **Relevance:** Recent categorical-native approach worth full-text follow-up. **Limitations:** Search excerpt only; direct page unavailable; do not infer performance. **Rights:** Rights not verified.

## L18 — HalfSpaceTrees implementation

River developers · Living docs · [latest docs; release unpinned](https://riverml.xyz/latest/api/anomaly/HalfSpaceTrees/)

**Evidence:** official docs. **Relevance:** Streaming fixed-partition anomaly model for numerical bounded features. **Limitations:** Score before update; feature scaling and mass window matter. **Rights:** BSD-3-Clause code; docs terms not audited.
