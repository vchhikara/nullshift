### 5.2 Suite B: nine completed sparse-delta experiments

The second archive's `13-Reference-Implementations/nullshift/{twin,detect,benchmark}.py` generates 420 days at enrolled populations 1,000, 10,000 and 100,000 with seeds 41, 72, 103. The retained main runs use `base_rate=0.004`, `severity=1`, `drift=0.2`, and a validation false-flag budget of 10%. Splits are training days 0–159; calibration 1, 160–209; calibration 2, 210–259; labeled threshold development, 260–319; test, 320–419. Each test has 26 fault-positive and 74 legitimate days. The preliminary run is not included. Features cover per-attribute event rates, unique affected identity rate, maximum cohort rate, target-category concentration, multi-event employee fraction, transition surprise, and missing rate. Robust MAD fits per weekday; Isolation Forest uses 160 trees; both fit numeric summaries. The max of their calibrated ranks is recalibrated using the second 50-day reference. The designation comparator is an upper-tail designation rate, not tuned fixed raw count or a seasonal model.

**Measured pooled counts across three seeds per population.** AP is the mean per-seed average precision (not AP computed on concatenated rank scores); FFR is FP/(FP+TN). Recalculation from each main run's `batch_scores.csv`, its `result.json` thresholds and retained `aggregate-batch-metrics.csv` reproduced all nine confusion and AP results. Separate fresh executions of the unchanged benchmark at 1,000/seed 41 and 100,000/seed 41 matched the original batch-model metrics, event metrics and event totals exactly. Other runs were checked against retained scores, not re-executed. These are reproducibility checks on the same generator and configuration, not confirmatory tests with new seeds.

| Population | Detector | TP | FP | FN | TN | Recall | FFR | Mean AP |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1k | Designation rate | 28 | 27 | 50 | 195 | 35.9% | 12.2% | 0.463 |
| 1k | Robust | 9 | 16 | 69 | 206 | 11.5% | 7.2% | 0.495 |
| 1k | Isolation Forest | 46 | 13 | 32 | 209 | 59.0% | 5.9% | 0.763 |
| 1k | Rank fusion | 31 | 14 | 47 | 208 | 39.7% | 6.3% | 0.683 |
| 10k | Designation rate | 50 | 60 | 28 | 162 | 64.1% | 27.0% | 0.545 |
| 10k | Robust | 73 | 15 | 5 | 207 | 93.6% | 6.8% | 0.841 |
| 10k | Isolation Forest | 42 | 9 | 36 | 213 | 53.8% | 4.1% | 0.799 |
| 10k | Rank fusion | 60 | 11 | 18 | 211 | 76.9% | 5.0% | 0.821 |
| 100k | Designation rate | 62 | 133 | 16 | 89 | 79.5% | 59.9% | 0.411 |
| 100k | Robust | 66 | 12 | 12 | 210 | 84.6% | 5.4% | 0.864 |
| 100k | Isolation Forest | 42 | 10 | 36 | 212 | 53.8% | 4.5% | 0.812 |
| 100k | Rank fusion | 51 | 10 | 27 | 212 | 65.4% | 4.5% | 0.843 |

Each row has 78 fault and 222 legitimate test-days. The always-release proxy would have 0 recall and 0 false flags; always-hold 100% recall and false flags, with precision 26%. There was no executed strong fixed percentage/count guard comparison beyond the learned designation-rate score. Realized review budgets differ; higher recall with higher false flags is not a like-for-like dominance result. At 1k, Isolation Forest dominates robust at these particular thresholds and on AP. At 10k/100k robust has higher recall and AP but also somewhat higher FFR than Isolation Forest. Rank fusion does not consistently improve either ranking or threshold performance. The observed false flag burden of designation-rate-only increases sharply with population, despite a 10% validation budget. This is not proof that all fixed or exposure-based thresholds fail.

**Family analysis from the saved scores:**

| Population | Model | Gradual (36) | Lookalike restructure fault (9) | Missing (9) | Bulk designation (6) | Legitimate restructure (6) | Legitimate promotion (3) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1k | Designation | 22 | 0 | 0 | 6 | 1 | 3 |
| 1k | Robust | 1 | 3 | 1 | 1 | 2 | 0 |
| 1k | IF | 6 | 9 | 9 | 6 | 6 | 1 |
| 1k | Fusion | 5 | 6 | 6 | 4 | 4 | 1 |
| 10k | Designation | 34 | 3 | 3 | 6 | 1 | 3 |
| 10k | Robust | 32 | 9 | 9 | 6 | 6 | 3 |
| 10k | IF | 4 | 9 | 8 | 5 | 6 | 2 |
| 10k | Fusion | 21 | 9 | 9 | 5 | 6 | 3 |
| 100k | Designation | 36 | 6 | 4 | 6 | 5 | 3 |
| 100k | Robust | 25 | 9 | 9 | 5 | 6 | 3 |
| 100k | IF | 11 | 9 | 4 | 4 | 6 | 3 |
| 100k | Fusion | 11 | 9 | 9 | 4 | 6 | 3 |

Counts are flagged days, including legitimate days; family names are generator labels. The remaining fault families include department mapping, manager misrouting and correlated changes. The benchmark counts consecutive fault-days as episodes and records first detection delay or no detection; it does not equate one flagged day with detection of the entire episode. Unlike suite A, larger-population suite B robust and designation models detect many gradual-fault days. This is consistent with increased fault counts relative to stochastic routine variation, different generated title transitions, injection fractions and operating thresholds; it is not evidence of a sequential detector, because the code still scores each day independently. The 100k designation detector's 36/36 gradual flags coexist with 133 false flags, making its apparent recall operationally expensive. The repeated lookalike restructures and benign restructures demonstrate ambiguity, not exact paired indistinguishability: the generator uses similar transformations but not identical counterfactual payloads.

**Calibration saturation:** `Rank.score` counts strictly smaller reference scores and divides by `m+1`. With `m=50`, score increments are 1/51; scores above every reference value share 50/51, and ties use the lower rank. The validation search maximizes TP under the false-flag budget, then favors fewer FP and higher thresholds, including a boundary just above the largest validation score. For 1k seed 41 and 103 robust selected a no-flag operating point; the ensemble did the same for seed 41. For example robust seed 103 selected about 0.9607843137254903, just above its maximum validation value; zero validation or test flags followed. It is not valid to interpret an empty set of flags as evidence of low risk. Saturation loses ordering among large extremes; no threshold can distinguish tied extreme groups without additional evidence. Low-support policy must abstain or route to controlled review, not silently adopt the no-flag boundary. Use longer independent calibration, retain raw magnitudes and explanatory features, tune on development only, and expose unsupported regimes. This behavior also explains how robust can have AP above the prevalence baseline but poor threshold recall.

**Population dependence:** `twin.py` changes the number of departments with population (up to 30), the manager pool scales with population, ordinary event rates fluctuate by weekday and sinusoidal annual component, and positive drift after day 280 increases normal activity. Faults use population-scaled fractions with a minimum size; normal counts are Poisson-like. As `n` grows, sampling noise for many normalized counts shrinks while systematic drift remains. At small `n`, discrete counts and many ties interact with fixed feature floors, and the weekday fit uses roughly 22–23 training observations per weekday. At larger `n`, concentration, transition and cohort rate behavior changes as the synthetic manager vocabulary grows. These facts provide mechanisms for the observed ranking change, but only controlled ablations can attribute relative performance to each factor. Do not declare population size itself the sole cause.

**Event-level evidence:** the transition model learns smoothed old-to-new counts and reports `-log` transition probability. The separately thresholded event results, aggregated from nine run JSONs and cross-checked with `aggregate-event-metrics.csv`, are:

| Population | TP | FP | FN | TN | Recall | False flag rate | Mean AP |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1k | 869 | 160 | 363 | 1,584 | 70.5% | 9.17% | 0.884 |
| 10k | 7,616 | 1,182 | 4,787 | 16,847 | 61.4% | 6.56% | 0.859 |
| 100k | 76,285 | 11,713 | 58,742 | 163,875 | 56.5% | 6.67% | 0.846 |

Precision is respectively 84.5%, 86.6%, 86.7% under the simulated event prevalence. These are event labels, not broadcast batch labels; they cannot be merged with batch performance. Raw event scores were not retained, so independent recomputation of all event rankings from stored rows is impossible; selected re-executions reproduced the event metrics. The model misses common but wrong transitions and lacks context for organizational authorization and graph relations. It is a useful localization baseline, not a complete correctness classifier.

**Implementation-level defects and research limitations:**

1. The benchmark learns the transition model on all 160 training days, then retrospectively featurizes these same days using the finished transition model. Held-out data are not used to fit it, but training transition scores benefit from the events being scored and may differ systematically from out-of-sample scores. Correct with forward-chained feature construction or a separate earlier transition reference; freeze the resulting feature pipeline and validate train-serving parity. The held-out scores are causal relative to the full training window, but the training reference is in-sample.
2. `TransitionModel` allocates an unseen bucket in its denominator; individual unseen raw values each receive the bucket's smoothed score unless they are explicitly mapped to a common category. This is defensible as an unseen-category heuristic but not a normalized distribution over arbitrarily many raw values. Freeze vocabulary, map to `OTHER/UNK`, and log unseen novelty separately. High-cardinality manager IDs especially need backoff and structural context.
3. `twin.py` computes active status exposure but yields `Batch(..., n, ...)`; cohort exposure is based on all enrolled identities. It samples from enrolled identities and uses the fixed enrolled denominator. That is not a validated active-employee rate. The manager IDs are a separate synthetic pool, not real identity-to-manager edges; graph correctness is untested. Population does not truly grow/shrink. `features()` counts events by attribute and treats more than one event as a multichange; the generator forbids repeated `(i,a)` within a day, but a real feed does not. Use distinct per-attribute identities and distinct attribute sets.
4. The source fault overlay is repaired each day by construction; no actual observed corrupt state persists into the next batch. The scheduled fault phases repeat and validation/test share fault families; new timing alone is not a hidden scenario family. A fault can overwrite the family designation even on a scheduled planned day; evaluate explicit mixed legitimate/fault labels rather than one batch-level family. The truth label is not a detector input in existing tests, but the generator is easy to learn indirectly through regular patterns. Independent hidden scenarios and a different generator are required.
5. Normal seasonal structure is simplistic and training/calibration do not span repeated annual cycles. The 10% validation FFR constraint is a synthetic workload budget, not an operational false hold guarantee. The calibration-2 reference for fusion is separate, but max-rank quantization still discards magnitude. Neither AP nor PR-AUC validates the final policy. The supplied model tests verify selected mathematical behavior only.

