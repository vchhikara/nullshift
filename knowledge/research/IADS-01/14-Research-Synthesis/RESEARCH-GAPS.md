# Research gaps and next acquisitions

## Critical unknowns
1. Actual HR API contracts: full/delta, completeness, immutable IDs, source sequence, pagination and effective dates; IGA mapping policies, release API and idempotency support.
2. Authorized historical data and incident/review labels; verified access impact; tenant population and seasonal cycles. Need multiple years if annual seasonality is important; avoid assuming available history.
3. Real anomaly prevalence, review capacity/SLA and asymmetric costs (erroneous grants vs missed leaver revocation vs disruption from false hold). Determine tenant-specific operating points; evaluate false negatives with unflagged sampling.
4. Legitimate exceptional change provenance; distinguish statistically identical valid/invalid batches. Reliable approval/change-ticket links and authority semantics needed.
5. Feature sparsity and new values, hierarchy semantics and privacy, deployment latency and throughput, dependency among streams, multiple-testing calibration and robustness to correlated contamination.
6. Comparative results with real chronological splits, unseen scenario types, multiple tenant sizes, cold starts and drift. No direct benchmark evidence in examined sources.

## Acquisition backlog
Direct file transfer in execution environment failed. Retrieve permitted full-text primary papers via venue OA link or institutional repository only after verifying license for each artifact; use DOI and registry canonical URLs, no access bypass. Inspect licensing and actual contents, record version/commit, retrieval date, file hash and provenance. Priority P17/P18 (collective/categorical subsets), P02/P03/P07/P08/P09/P10 (baseline candidates), P22/P23/P25/P26 (adaptation/calibration), P30/P31/P32 (evaluation). Retrieve primary P36 metadata/full text and verify authors, rights and results. Conduct systematic backward and forward citation screening with year/topic filters; inspect recent work, including 2025–26 proceedings, not just search snippets. Search ODDS via official alternate public source; failed direct open noted. Identify appropriate authorized graph and longitudinal HR datasets rather than downloading unrelated sensitive data. Evaluate dataset-specific licenses, not repository code license alone. For ISO standards use organization-provided licensed access, do not redistribute. Full-text review and code/dataset acquisition remain open; this is a useful scoping and prototype research edition, not a complete exhaustive knowledge corpus.

## Proposed experiment priority
Freeze data contract and reference split; reproduce simple models first; vary corruption and benign shift independently; compare candidates under identical causal information; verify quarantine/replay and approval invariants; run stress and fault injection; then evaluate complex models and production readiness. Track gaps in source registry and acquisition log; never mark attempted work complete without artifact evidence.
