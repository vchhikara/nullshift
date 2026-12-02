### 5.3 Cross-suite reconciliation

| Dimension | Suite A | Suite B | Implication |
|---|---|---|---|
| Generator and exposure | Fixed initial 3,000; active-pre-day metadata; explicit observed vs intended rows | Fixed enrolled population at three sizes, stochastic sparse deltas, differing cohort/manager structures | Denominators, fault injection, routine variation and features differ |
| Split | 180 train, 120 clean calibration, 120 test | 160 train, two 50-day calibration sets, 60 labeled threshold-development, 100 test | Equal alpha vs optimized development budget are different operating points |
| Test prevalence | 14/120 (11.7%) | 26/100 (26%) per run | Precision/AP not comparable across prevalence without context |
| Detectors | Weekend MAD, overall unique volume, Isolation Forest, trivial policies | Per-weekday robust, designation-only upper rank, IF, max-rank fusion; event surprise | Distinct feature meanings and modeling capacity |
| Faults | Explicit incomplete/replay/late/invalid categorical overlays plus gradual | Valid-category lookalikes, missing, correlated and repeated gradual overlays | Many scenarios are not equivalent; suite B does not test real pagination or replay |
| Labels | Batch day from schedule | Batch from injected fault events; event truth separately | Classification grain and label generation differ |
| Ground truth | Intended-state replay with fixed initial population | In-memory intended state with daily overlay | Both simplify persistent contamination and downstream effects |

There is no valid single pooled benchmark across the suites. Observed relative performance supports implementing robust statistics and Isolation Forest as candidates with better calibration, not choosing a universal winner or tuning thresholds on these already observed test sets. Both support adding explicit integrity checks and corroborating evidence for legitimate changes. The hard research question is the *incremental value* of adaptive detection over well-tuned fixed and contextual statistical safeguards at an equivalent prospective review budget and severity coverage, not whether ML can recognize an obvious spike.

