## SIM - synthetic twin and scientific validation

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| SIM-01 | Stateful organization twin with real manager employee IDs/relationship graph, changing population, hierarchy, business calendars, role policies, realistic join/move/leave, source/target behavior | Generator validation and reproducible seeds, graph integrity, effective time and eligibility checks; persistent corruption changes actual observed state, not just one-day overlays |
| SIM-02 | Diverse faults: bulk/subtle correlated and wrong-but-valid values, privileged impact, termination, graph corruption, gradual drift, partial/duplicate pages, replay, mapping/schema changes, concurrency/partial target delivery | Family-level tests, matched legitimate mass reorg versus corruption requiring independent authorization; clean truth separated from detector input |
| SIM-03 | Temporal train/calibration/test split, immutable configs, prospective hidden seeds/scenario families, tenant-held-out variants and independently designed generator changes; prevent tuning on held-out data | Record hashes and point-in-time fit scope; independent acceptance design; fresh holdout after model/policy changes influenced by test outcomes |
| SIM-04 | Fair fixed count/percentage, seasonal, robust, categorical/sequential, Isolation Forest challenger, detector bank and policy comparisons at matched hold budgets/recall | Counts/PR-AUC/AP, recall by severity/family, false holds, event/batch/episode metrics, detection delay, uncertainty, calibration, abstention, explanation/impact and review workload; baseline parity |
| SIM-05 | Uncertainty and rare-event burden, report clustered/blocked intervals and sample sizes; no synthetic-to-real claims | Separate reference, tuning and held-out results; show sensitivity to prevalence, cohort size and drift; actual false-hold workload rather than nominal alpha |

