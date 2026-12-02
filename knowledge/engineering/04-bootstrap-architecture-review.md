# Mandatory independent architecture challenge (before START)

The initial session must perform a genuine architecture review, not accept either the starter stack or the research conclusions uncritically. This is an engineering decision checkpoint, not a second generic literature review. Work read-only against research artifacts and pre-existing user work. No substantive NullShift implementation before owner START; disposable capability probes, document creation and permitted dependency/environment verification are allowed.

## 1. Establish evidence and assumptions


## 2. Challenge every major architectural decision

Document alternatives, acceptance consequences, evidence and chosen direction in local ADRs. Prioritize failure semantics over popularity. Ask at least:

- Is batch-first modular deployment appropriate for source completeness/ordering and daily workload? Is streaming really needed? Compare incremental processing plus sealed admission.
- PostgreSQL versus MySQL/InnoDB (and a genuinely relevant distributed SQL alternative if warranted): tenant isolation, scoped relational constraints, locks/versioning and retries, partitioning, bulk ingestion, outbox, backups, actual support/operations. Compare official docs for supported versions. Propose fair workload tests, not fabricated speed rankings. PostgreSQL is the starting choice, not a popularity argument.
- Where is authoritative state stored, and where should raw artifacts, snapshots, change history, features and model artifacts live? Explicitly challenge Arrow/Parquet + Polars + DuckDB versus SQL-only/other columnar designs; evaluate artifact/DB failure ordering, storage growth, immutable evidence, recovery and privacy. Retain separate data/analytical/control boundaries even if a better technology is proposed.
- Are release, review, publication and reconciliation truly independent authorities/identities? Can every source path, stale result, crash, retry and target ambiguity be controlled? Can the state machine be modeled and verified? Can urgent revocation avoid creating a general bypass? What assumptions are required to make the invariant enforceable?
- Are planned ML methods scientifically appropriate for small/sparse/large cohorts, seasonal data, persistent corruption, drift, calibration saturation, multiple comparisons and indistinguishable legitimate changes? Compare the actual two exploratory suites with their differing evaluation setups; choose candidates and strong matched baselines; do not pick a winner from them alone.
- Is the impact estimator truly side-effect-free? Are independent mock HTTP source/IGA and effect ledger realistic? Which supported stock connector is feasible given version, licensing, readback, pagination and approval semantics? What remains unknown without authorized deployment?
- Is Python plus compiled columnar libraries sufficient? Is the service/worker split minimal and secure? Evaluate alternative API/runtime/auth/storage/workflow options only for concrete needs. How will the design scale with bounded memory and concurrent tenants? What profiling trigger warrants an extra component?
- Are schema/API versioning, auth, RLS, secrets, artifact access, backup/restore, operational observability, test strategy, synthetic truth, performance measurement and deployment/release controls sufficient? Identify non-negotiable requirements, conditional hardening and implementation dependencies.

## 3. Mandatory installed architecture research tools

For each software architecture/interface/integration mechanism study, explicitly invoke/consult both local installed tools (read real tool instructions and use supported tools):

- Reverse API Engineer: https://github.com/kalil0321/reverse-api-engineer
- REA (Reverse Engineer Anything): https://github.com/morluto/rea

Use them for authorized local artifacts/open-source/license-permitted code and runtime behavior, and observable HTTP contracts in owned or explicitly authorized local sandboxes. Use public documentation/source for commercial or inaccessible systems. Do not force an inapplicable capture; note exact reason if no HTTP surface, no permitted binary or unavailable tool, use appropriate official docs/source and permitted local checks. No credential collection, third-party production probing, access-control bypass, paid-feature circumvention, private source copying or external trace uploads. Record actual tool/version/path, target/revision, scope, method executed, sanitized evidence, observed versus inferred, limitations and resulting ADR. Verify current versions, licensing and security/support before dependency pinning; no guessed CLI syntax. No reinstall of functional tools.

## 4. Independent review

An independent review of the architecture is recorded in docs/review/.

## 5. Readiness deliverable and mandatory stop

Create CONTRIBUTING.md, PLAN.md, Progress.md, README.md, .gitignore, minimal skeleton and necessary initial ADRs/contracts/requirements-to-test traceability. No fake implementation or test success. Report: actual environment and repo state; research ingested, discrepancies; selected stack and plane boundaries; top evidence-backed changes from initial design; tool use/results or limitations; reviewer findings and actions; source/target assumptions and scope; exact first executable safety-kernel milestone; plan for real PostgreSQL, artifact consistency, independently simulated effects, security, experiments and benchmarks; unresolved blockers/risks. Show where evidence and decisions are stored. No substantive implementation until owner explicitly says START. Do not interpret this bootstrap prompt itself as START. No further planned pauses at milestones after START.
