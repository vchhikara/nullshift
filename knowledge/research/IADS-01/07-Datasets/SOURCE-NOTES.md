# Source notes: Datasets

Original research notes based on observed abstracts, metadata, repository pages or official documentation, not a claim of full-text peer review. IDs resolve in the [source registry](../15-Source-Registry/SOURCE-REGISTRY.csv).

## D01 — Comprehensive, Multi-Source Cyber-Security Events

A. D. Kent; LANL · 2015 · [10.17021/1179829](https://csr.lanl.gov/data/cyber1/)

**Evidence:** official dataset page. **Relevance:** Authentication, network and process logs across 58 days; authors describe 1.648B events and 12,425 users. **Limitations:** No HR attribute mutations; access form, size and downstream rights review. **Rights:** LANL waiver language and access form; no redistribution attempted.

## D02 — User-Computer Authentication Associations in Time

LANL · Date not confirmed · [LANL auth dataset](https://csr.lanl.gov/data/auth/)

**Evidence:** official dataset page. **Relevance:** Longitudinal user-computer associations; graph/change benchmark proxy. **Limitations:** No HR attributes or provisioning ground truth; access form. **Rights:** Terms/access form require review.

## D03 — Insider Threat Test Dataset

CERT/SEI · 2016-11-28 record · [10.1184/R1/12841247.v1](https://www.sei.cmu.edu/library/insider-threat-test-dataset/)

**Evidence:** official dataset page. **Relevance:** Synthetic activity and insider scenarios with answer keys; potentially organizational context. **Limitations:** Release-dependent fields and labels; not real HR or upstream corruption ground truth. **Rights:** Dataset license not verified.

## D04 — Numenta Anomaly Benchmark

Numenta · Living repo; v1.1 described · [NAB v1.1; master inspected](https://github.com/numenta/NAB)

**Evidence:** repo and connector data README/12-line sample. **Relevance:** Univariate timestamped real and synthetic series with anomaly windows; transfer benchmark. **Limitations:** Not collective categorical identity data; dataset-specific rights may differ. **Rights:** MIT code; individual data rights not audited.

## D05 — Adult

UCI Machine Learning Repository · 1996 · [UCI dataset 2](https://archive.ics.uci.edu/dataset/2/adult)

**Evidence:** official dataset page. **Relevance:** Mixed categorical/integer attributes; tests preprocessing and rare categories. **Limitations:** Income classification snapshot, no temporal labels; sensitive demographics must not drive employment scoring. **Rights:** Dataset terms not checked.

## D06 — Employee Attrition AIF360

IBM · Living repo · [Repository](https://github.com/IBM/employee-attrition-aif360)

**Evidence:** repo page. **Relevance:** HR-themed attrition modeling and categorical representation reference. **Limitations:** Snapshot rather than transitions; provenance and rights not audited. **Rights:** License/data rights not verified.

## D07 — ADBench repository

ADBench authors · 2022 project · [Repository](https://github.com/yzhao062/ADBench)

**Evidence:** repo page. **Relevance:** Tabular anomaly benchmarks with varied contamination and supervision. **Limitations:** Heterogeneous dataset provenance; underlying rights must be checked individually. **Rights:** Code and dataset terms not audited.

## D08 — TSB-AD

TheDatumOrg · 2024 project; leaderboard update 2026-10-20 observed · [TSB-AD](https://thedatumorg.github.io/TSB-AD/)

**Evidence:** official project page. **Relevance:** Time-series benchmark with reliable metrics and public comparison. **Limitations:** Different anomaly granularity; per-dataset licensing and split audit needed. **Rights:** Mixed data terms not verified.

## D09 — Massive Online Analysis (MOA)

University of Waikato project · Living project · [MOA](https://moa.cms.waikato.ac.nz/)

**Evidence:** official project page. **Relevance:** Streaming generators and concept-drift evaluation; transferable methodology. **Limitations:** Mostly generic stream tasks; no HR-to-IGA ground truth. **Rights:** Exact license/version not audited.
