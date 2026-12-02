## 11. Safe Adaptive Learning

### 11.1 Separate decisions and data lineage

Release approval asks whether a specific candidate may drive access effects now. Correctness verification asks whether source changes are factually legitimate and complete. Training eligibility asks whether that verified observation is appropriate for a specific historical reference/regime and feature pipeline. These are three decisions. A high-impact emergency release can be authorized while uncertain as training evidence; a rejected batch may later be confirmed legitimate but needs separate adjudication; a correctly authorized reorganization may be unsuitable for an ordinary-day baseline. An applied target receipt shows an effect, not correct HR truth. No direct `approved -> train` transition.

Record `label = UNKNOWN | VERIFIED_NORMAL | VERIFIED_PLANNED | CONFIRMED_FAULT | DISPUTED`, provenance (HR source owner, approved change record, reconciliation or independent audit), verification timestamp, scope and label confidence/limitations. Record per-batch/event verified labels and eligibility decision with approver, cutoff, regime and reason; only separately verified normal/eligible planned data enter designated references. Eligibility depends on point-in-time data and confirmation cutoff, not merely current label. Use an append-only label/retraction history; corrections invalidate affected training dataset and models, trigger controlled rebuild/rollback. Exclude quarantined, unresolved, corrupt, incomplete or duplicate data from champion learning; keep them for forensic/diagnostic analysis and challenge sets. Observed-stream features may monitor suspects separately but cannot update trusted normal baselines. Protect baseline and model artifact store with independent ACLs and integrity hashes.

Selection bias: training exclusively on reviewed/approved batches can preferentially retain unusual cases or filter normal variations near the boundary; unflagged corruption can silently enter history if approval is treated as a label. Use stratified random audits of apparently ordinary batches independent of score, with known selection probabilities and source-owner evidence. Include legitimate exceptional changes as a distinct labeled context rather than remove every reviewed normal. Track label lag, coverage, missing/disputed labels and selection mechanism by cohort and score stratum; where defensible use weighting for known sampling probabilities, otherwise report bias. Do not train supervised probabilities on selective synthetic or review-only labels. Hold out distinct incidents and tenants; data access and consent/retention rules still apply to sampling.

### 11.2 Model lifecycle and drift

```mermaid
flowchart TD
  A[Immutable observed and approved history] --> L[Independent verification and sampled normal audits]
  L --> E{Training eligible for named regime?}
  E -->|No or disputed| X[Retain for diagnosis; exclude from reference]
  E -->|Yes| D[Versioned dataset and point-in-time feature build]
  D --> F[Train candidate and freeze parameters]
  F --> C[Separate calibration and validation]
  C --> S[Shadow scoring and champion comparison]
  S --> P{Promotion criteria and authority}
  P -->|Fail or unresolved| X
  P -->|Pass| V[Signed model/calibration artifact]
  V --> G[Atomic active pointer and rollback target]
  G --> M[Production scoring only]
  M --> W[Drift, support, workload and incident monitoring]
  W -->|Concern| H[Freeze adaptation; investigate]
  H --> L
  W -->|Verified regime and scheduled refit| D
  G --> B[Controlled rollback to compatible prior model]
```

Training data manifest binds immutable event/label references, verification cutoff, split boundaries, point-in-time feature code, mapping/taxonomy, algorithm/config, random seed, library environment, training reference period and checksum. Feature construction uses only history available as of each observation; transition reference for train examples uses a separate warmup period or rolling-origin out-of-fold scores. Avoid the retrospective train-feature mismatch in suite B. Store model, calibration and feature schema as one compatible release; signed/hash-verified artifacts, read-only loaded from trusted registry. Use safe non-executable serialization where feasible (JSON numeric parameters and vocabulary; explicit trusted formats for trees, or reviewed model loader); never load pickle/joblib from untrusted sources. Score does not update model parameters, including incremental estimators.

Use two references: protected long-term verified anchor and candidate short-term verified regime. Monitor signed residuals, support, predicted vs observed false-flag rates from adjudicated samples, changes in distributions, label lag, source/mapping change and IGA impact mismatches. Automatic recalculation of *candidate* rolling summaries is allowed only from eligible verified observations, within configured update limits and with lineage. Do not automatically replace the active champion on a drift alert. New mapping/structure, persistent anomalies, suspicious label patterns, coverage decline, major regime shifts, contaminated reference, unresolved incidents or calibration violations suspend adaptation. Independently confirm regime (HR change plan, owner and sample verification), then train/shadow a new candidate. Allow routine automatic promotion only later for tightly defined low-risk refits if pre-authorized policy, adequate verified support, independent validation, no severe regressions, bounded parameter/reference change, rollback and monitoring all pass; initially require explicit authorized model promotion. Human approval of a batch does not authorize model promotion.

Shadow champion and challenger on same future batches, record counterfactual review/impact outcomes without dispatching challenger decisions, evaluate paired differences at fixed budget and severe-case coverage. Promotion requires independent adjudication, reference stability, supported calibration, no safety regression, signed artifact, compatible features/policy and staged tenant rollout; store previous compatible version and pointer change transaction. Rollback restores compatible scoring and calibration bundle, not old business policy or a stale identity state. Pending assessments depending on retired/compromised model become stale as policy dictates; already applied effects require reconciliation, not retroactive alteration. Handle cold start with conservative explicit review and simple configured limits, pooled models only with proper isolation and validation; no zero-shot claims about an unknown organization's behavior.

