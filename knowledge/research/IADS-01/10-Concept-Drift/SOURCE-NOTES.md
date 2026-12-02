# Source notes: Concept Drift

Original research notes based on observed abstracts, metadata, repository pages or official documentation, not a claim of full-text peer review. IDs resolve in the [source registry](../15-Source-Registry/SOURCE-REGISTRY.csv).

## P22 — Bayesian Online Changepoint Detection

Adams; MacKay · 2007 · [arXiv:0710.3742](https://arxiv.org/abs/0710.3742)

**Evidence:** abstract. **Relevance:** Online posterior over run length identifies regime changes. **Limitations:** Hazard and predictive model misspecification; abrupt changes not necessarily malicious. **Rights:** Preprint; redistribution not verified.

## P23 — Learning from Time-Changing Data with Adaptive Windowing

Bifet; Gavalda · 2007 · [10.1137/1.9781611972771.42](https://doi.org/10.1137/1.9781611972771.42)

**Evidence:** abstract. **Relevance:** ADWIN compares subwindow statistics and adapts history length. **Limitations:** Dependence, boundedness assumptions; detector alarms do not authorize adaptation. **Rights:** Publisher rights not verified.

## P24 — A Survey on Concept Drift Adaptation

Gama; Zliobaite; Bifet; Pechenizkiy; Bouchachia · 2014 · [10.1145/2523813](https://doi.org/10.1145/2523813)

**Evidence:** abstract. **Relevance:** Taxonomy of drift detection, adaptation and evaluation. **Limitations:** Supervised concept drift differs from unlabeled distribution shift. **Rights:** Publisher copyright; citation only.

## L17 — ADWIN implementation

River developers · Living docs · [latest docs; release unpinned](https://riverml.xyz/latest/api/drift/ADWIN/)

**Evidence:** official docs. **Relevance:** Practical adaptive window drift detector; use separate monitoring track. **Limitations:** False alarms and regime contamination; tune on accepted stream. **Rights:** BSD-3-Clause code; docs terms not audited.
