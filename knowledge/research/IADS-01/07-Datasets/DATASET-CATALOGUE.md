# Dataset catalogue and fitness

No external full dataset is bundled. No source reviewed supplies real HR-to-IGA batch incident truth with access-impact labels. The generated fixture in this edition is separate from external data.

| ID | Resource | Appropriate use | Inappropriate use / access |
|---|---|---|---|
| D01 | LANL multi-source cyber events, 58 days | Large event/identity-graph stream engineering; temporal association | Not employee attribute changes; published access form, not submitted; large transfer, review rights |
| D02 | LANL auth associations | Graph/time aggregation, temporal change stress | Not HR; form not submitted; no access decisions |
| D03 | CERT/SEI synthetic insider test dataset | Behavior streams, synthetic scenario labels, release-specific organizational context | Not actual employee feed or upstream rule failures; check version/data terms |
| D04 | NAB | Univariate online detection, early detection protocol, synthetic and observed time series | Not multivariate identity data; code MIT; individual data rights not audited; only code/license acquired |
| D05 | UCI Adult | Categorical preprocessing and mixed-feature sanity checks | Income label not anomaly, snapshot, no longitudinal or causal ground truth; avoid demographic-based decisions |
| D06 | IBM attrition example | HR-themed schema exploration | Attrition snapshot/target not anomalies; license and original provenance not audited |
| D07 | ADBench | Compare tabular algorithms and supervision/contamination | Dataset-specific terms and split protocol; no HR gate or authorization harm |
| D08 | TSB-AD | Time-series reliability and range metrics | Indirect; dataset-specific terms, timestamp/anomaly conventions differ |
| D09 | MOA | Controlled synthetic drift and stream evaluation | Generic generators, not realistic organization changes |
| SYN-001 | NullShift deterministic synthetic fixture | Test ingestion, feature semantics, known fault types, temporal split and replay | Fictional identities, invented frequency and incidents, no real-world efficacy or production sizing evidence |

Public accessibility does not imply redistribution. Real logs can contain sensitive pseudonymous data. Evaluate collection purpose, rights, consent/contract where required, data minimization, licensing, anonymization, usage and retention before acquiring. No unauthorized data acquisition.

## Synthetic and authorized evidence tiers
Synthetic ground truth labels injected causes; a real outcome requires verified upstream cause and IGA effect. Prefer authorized de-identified event-level changes, counts, source metadata, approved change calendar, hold/release outcomes and target reconciliation. Avoid collecting names, addresses, government IDs, personal demographics, salary or unnecessary attributes. Aggregate when possible while preserving transition and cohort statistics, not employee linkage outside legitimate research. Keep identity of real individuals inaccessible to experiment artifacts. Check representativeness and label uncertainty, use chronological rather than random row splits. External benchmarks only supplement; don't claim their scores measure domain performance.
