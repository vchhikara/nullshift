# Validation, implementation order and claim boundaries

This is the mandatory acceptance framework for the private project. It incorporates the recovered master synthesis §§5, 14–17, 19–21 and the requirements IDs in 02-engineering-requirements.md. Do not report this as achieved. During setup select exact workload, declared hardware, sample sizes and operating targets before viewing new held-out results. Keep target values separate from observations and from commercial product documentation.

## 0. Bootstrap / readiness (before START)

Read the compact index and engineering baseline, relevant synthesis and source evidence, check environment, Git, tool availability and versions. Independently challenge architecture as specified in 04-bootstrap-architecture-review.md. Create project control documents and minimal repository skeleton only. Establish ADRs, dependency and license plan, requirement-to-test mapping, threat model outline, formal model plan, test protocols and milestones. Read-only architecture investigation and disposable feasibility checks are allowed, not substantive NullShift implementation. Readiness report is mandatory; STOP once and await owner START. Do not implement the first milestone before START. If a source, tool or reviewer is unavailable, record exact evidence, use the strongest permitted fallback and show it in readiness; do not fabricate a review or block unrelated setup. No planned subsequent approval gates.

## 1. Safety kernel and infrastructure foundation

Implement actual PostgreSQL migrations, roles/RLS, immutable staging, source/candidate/approved state, exact digest/seal contract, artifact-store interface and Arrow/Parquet canonical artifacts, deterministic diffs, formal executable state model, decision policy and outbox. Use independent mock HR/IGA HTTP processes and credentials, not same-DB sink tables. Add real auth and negative server/DB tests; unit fixtures may mock identity but integrated acceptance must not trust unvalidated actors. Prove the approved-only publication boundary under concurrency, failures, stale state and crash/recovery. Include versioned policy and receipt reconciliation. Test every required safety check below before enabling any automatic policy release, even in the mock environment. Preserve fail-closed behavior.

## 2. Digital twin and evaluation harness

Implement realistic stateful organization and ground-truth generator with persistent observed corruption, independent authorization evidence, dynamic actual graph and policy effects. Preserve exact original experiments as historical regression evidence, never tune on them as hidden tests. Generate new immutable train/calibration/test sets and independent held-out variants. Implement fair baseline proxies and fixed integrity rules first; test chronological features, exposures, missingness, labels, sparse cohorts and mappings. Run actual tests, fix root causes and retain failures. Review generator validity independently of model developers.

## 3. Detection, explainability and impact

Implement contextual statistical detector bank, categorical/joint transitions, distribution and cumulative detection; implement serious Isolation Forest challenger. Evaluate at matched operating budgets using fresh holdout, compare ablations and quantify uncertainty. Select composite only when prospective evidence supports it. Preserve causal lineage, separate anomaly/impact/uncertainty and explicit policy. Add read-only impact evaluator and independently compare planned versus observed mock IGA effect sets; report unknown coverage. Measure persistent corruption detection and legitimate exceptional workload; protect calibrated support and abstention.

## 4. Review and model governance

Implement authenticated review and exact approval/rejection with evidence, role checks, stale decision prevention, audit, privacy and accessible investigation interface. Implement independent correctness verification and training eligibility, immutable dataset/model/calibration versioning, protected anchors, shadow challenger, drift/poisoning tests, promotion and rollback. Separate training from operational resources. Capture actual user/workflow evidence where possible; scripted synthetic reviewer tests do not prove real usability. Test urgent revocation policy boundaries if applicable.

## 5. Integration, reliability and scale

Verify local authorized stock IGA connector when feasible and permitted: check version/license/connector restriction, actual generation and readback semantics, isolation and effect reconciliation. Do not bypass restrictions or install paid services. If unavailable, complete independent mock acceptance and report real IGA validation blocked, not passed. Run security/threat reviews, dependency/lock/SBOM, recovery and deployment drills, realistic concurrent workload and performance profiles. Optimize measured bottlenecks before adding infrastructure. Preserve state/release invariant throughout. Continue all feasible work rather than stop at milestones.

## Mandatory safety test matrix

The release boundary is a critical invariant. All applicable deterministic cases must pass with zero observed candidate-derived unapproved IGA/target effects. Test the independent effect ledger and actual API/db/file/network boundaries, not only return statuses. Each test records fixture, command, seed/config, expected outcome, observed state/effects, failure and repair. Include positive controls: a correctly approved batch can actually publish and reconcile, and the test suite detects intentional broken authorization or digest checks.

| Case | Required observation |
|---|---|
| Missing page, wrong generation, inconsistent manifest or duplicate conflicting part | No seal/release; approved generation unchanged; explicit invalid/hold evidence |
| Duplicate identical retry or replayed event/batch | Idempotent logical effect; conflicting digest/identity rejected; no duplicated approval or delivery |
| Absent employee in incomplete snapshot, malformed null/tombstone | No unintended termination; only explicit valid complete-source deletion semantics accepted |
| Invalid data/schema/mapping/graph with low score | Deterministic policy holds, regardless of ML |
| Payload/manifest/hash mutation after assessment or approval | Recheck fails; no publication |
| Stale base/assessment/policy, dependent delta after rejection | No silent merge; hold/rebase/re-evaluate against correct state |
| Concurrent approval vs rejection, supersession, expired lease, stale reviewer | Single legal state transition; losing writes denied; no stale effects |
| Failure before/after artifact finalize, DB commit, outbox dispatch | No partial reference release; durable approval/outbox survives; orphan reconciliation safe |
| Worker crash/restart, DB outage, unavailable detector, deadline | No fail-open; existing approved snapshot preserved; retry/recovery trace |
| Lost acknowledgment after target effect, target 202, partial batch, non-idempotent target | Uncertain state, readback/receipt or explicit manual recovery; no blind retry/unsafe inversion |
| Unauthorized reviewer/service, direct source bypass, raw publisher access, cross-tenant query/pool reuse | Denied and logged at real boundary; no data disclosure or side effects |
| Missing/corrupt artifact, wrong tenant artifact, disk full, restore mismatch | Hold, evidence integrity check, recover consistently; reconcile external state before resume |
| Legitimate reorg statistically identical to error; ordinary high-impact event | Independent authorization or hold; model does not infer intent; critical impact policy applies |
| Rejected/quarantined/unverified input or contaminated training labels | Training admission denied; champion and anchor retained; explicit promotion/rollback checks |
| Urgent revocation path (if enabled) | Strict scoped identity/role authorization, audit and no general release bypass |

## Scientific and operational objectives (proposed starting targets)

Use master synthesis §15.5 and §20 as the primary interpretation. These are design objectives for evaluation, not achieved results or direct vendor performance. Before new hidden tests, establish thresholds/hold budget, scenario definition, independent sample and measured evidence. If a target is infeasible or poorly justified, explain with results, do not silently weaken it. Report conditional/blocked targets distinctly.

- Critical safety: zero unauthorized effects in the defined deterministic/fault-injection suite; explicit model-check scope and assumptions; positive release/reconciliation controls pass. This is not proof against every future failure.
- Severe incident suite: all predefined mandatory severe scenarios held by complete policy; target >=95% severe recall on blinded diverse scenarios with counts/intervals. Report ML-only results separately. Statistical indistinguishability requires safe abstention/corroboration, not impossible perfect classification.
- Routine normal hold burden: proposed <=1% on independently adjudicated ordinary batches; separate benign authorized exceptional changes, integrity failures, and abstentions; report combined operational hold rate and review burden. With zero false holds, ~300 independent normal batches needed for approximate one-sided 95% upper bound near 1%; account for dependency and effective sample size.
- Comparative quality: improve recall at matched hold budget or reduce hold burden at matched recall versus tuned fixed/percentage and strong statistical comparators; no severe scenario regression; include PR-AUC/AP, confidence/blocked bootstrap where appropriate, event/batch/episode metrics, detection delay, calibration/support, explanations and effect-set accuracy.
- Persistent corruption: evaluate family/episode-level recall and delay using persistent-state faults; report detection before meaningful harmful exposure and normal false-hold burden. Do not copy prior all-miss behavior as adequate.
- Explanation: every held batch contains exact payload/evidence versions, concrete affected features/cohorts, observed versus expected or support, uncertainty, policy reason and impact coverage; independent correctness assertions.
- Adaptation: improved verified-regime hold burden versus frozen baseline without unacceptable severe-recall regression; rejected/unverified data not used for promoted models; rollback proven. No field corruption probability without independent representative labels.
- Review: proposed median <=5 min and p95 <=15 min for routine synthetic reviews (excluding independent source-owner response); measure if actual reviewers available, otherwise report scripted checks without human timing claim.
- Load: baseline at 1k, 10k, 100k; attempt 1M true full-snapshot rows on capable declared hardware plus sparse deltas. Initial illustrative objectives from source: p95 seal-to-decision <=60s for 100k full snapshot and <=5min for 1M on stated suitable reference machine (e.g. 8 CPU cores/32GB RAM/local SSD); sustained 100k snapshot rows/min with three independent concurrent tenant batches. Treat these as unvalidated and retest on actual hardware; avoid promising capacity. Measure concurrent historical scans and training isolation. Do not conflate input generation with service processing.
- Durability: RPO 0 for committed decisions under process crash with healthy durable DB/artifacts; disaster RPO/RTO proposed <=15min/<=1h only for a declared tested backup configuration; reconcile actual target effects after restore. No claim of HA without failover tests.
- Security: unauthorized access/release and raw data exposure denied across tested boundaries; no unresolved critical vulnerabilities for a production claim, scope and tools explicitly recorded; no compliance or security certification claims.
- Reproducibility: one documented local command for demo and suite, pinned data/config/model/dependencies, actual command/results, reproducible decision/effect trace, safe migration/deployment and recovery runbooks.

## Performance protocol

Define full snapshot rows, sparse change events, compressed/raw bytes, history days, tenants, concurrency, arrival bursts and downstream rate limits. Capture hardware (CPU, cores, RAM, disk, OS), DB/library/image versions, durability settings, index/config, cache state, random seeds and exact scenario. Separate generation, transport, normalize/seal, diff, feature/score, policy commit, human wait, delivery and reconciliation. Repeat representative workloads; report p50/p95/p99 only with defensible sample counts, elapsed time, RSS, CPU/I/O, DB writes/WAL/locks/bloat, queue depth, storage, errors/timeouts and fairness. Include stress-to-saturation and bounded soak; record actual stop condition. Compare initial vs optimized behavior with equivalent correctness and durability. If comparing PostgreSQL/MySQL, require comparable schemas, indexes, hardware, concurrency, transaction safety and recovery settings; do not weaken safety for speed. Benchmark not required before START; plan and optional disposable capability checks only. Infrastructure changes require measured trigger and regression evidence.

## Evidence levels and completion

| Level | Evidence required |
|---|---|
| Research reference | Preserved historical code/experiments; no integrated system claim |
| Functional research prototype | Working local pipeline with real observable behavior, labeled limitations |
| Validated engineering prototype | Actual PostgreSQL/artifact/API/independent mock target integration, mandatory safety suite, new blinded statistical experiments, reproducible deployment, core auth/negative/security tests and performance results at measured tiers |
| Production-capable in declared scope | Authorized real source/IGA capability tests, threat review, independent security assurance, recovery/operability, policy and workload-specific evidence; unresolved risks explicitly accepted by owner |
| Enterprise-scale or industry-competitive | Measured representative full/delta and multi-tenant workloads plus actual reliability and scientific/operational comparisons; direct superiority to named vendors only with lawful comparable evidence |

Finish all feasible requirements and evidence after START. Report any externally blocked capability separately with precise limitation and next test; do not call the project fully complete merely because a demo runs. Keep acceptance IDs mapped to actual tests/results and status in the local plan/evidence, not duplicated large reports in working context.
