# Architecture red-team (bootstrap)

## Reviewer status

| Review | Status |
|---|---|
| Independent human or model review | NONE |
| Self red-team (this file) | Done by the author (the author). It is not independent. Treat every finding as unreviewed. |

The ADRs below were amended after the external review (ADR-0004 rewritten, ADR-0009 added). The sections that follow are the first-pass self review and keep their original wording, except where an ADR now supersedes them. A named external review remains optional. The owner decides.

## Method

For each decision the author listed the failure cases that could break the safety invariant (`CONTRIBUTING.md`). The author then checked the claim against the baseline, the synthesis and the probes. Evidence labels: O observed locally, D documented, I inference, U unknown.

## Decisions and challenges

### 1. Batch-first modular application (ADR-0001)

- Challenge: daily snapshots need completeness proof. A stream cannot give it without a seal step. Streaming adds partition-local release risk.
- Result: keep batch-first. A hybrid (incremental feature reduction before the seal) is allowed later. Provisional output never reaches the release authority.
- Change trigger: a source that delivers continuous authoritative deltas with a low-latency requirement, and a measured batch delay that breaks the requirement.

### 2. PostgreSQL versus MySQL/InnoDB (ADR-0002)

- Native RLS: PostgreSQL has `CREATE POLICY` with `FORCE ROW LEVEL SECURITY` (D). The MySQL docs search found only definer/invoker views (I: no native row policy). Without RLS, tenant isolation moves into every view and every query.
- Transactional DDL, partial and expression indexes, `SELECT ... FOR UPDATE SKIP LOCKED`, `COPY`, advisory locks and serializable snapshot isolation exist in PostgreSQL (D, from the documentation set; to re-verify per version in M1).
- Risk accepted: PostgreSQL needs vacuum tuning. High-churn tables (outbox, leases) need a measured vacuum policy (STO-06).
- Decision: PostgreSQL 18.6 (Ubuntu build, runs rootless, O).
- Not done: a fair workload comparison. It is planned in PERF-04 only if a requirement-level reason appears. No speed ranking is claimed.
- Change trigger: a licensing or operations constraint, or a measured failure of a required property on PostgreSQL.

### 3. Storage planes: PostgreSQL, immutable artifacts, Parquet/Polars/DuckDB (ADR-0003)

- Challenge: SQL-only storage keeps one failure domain, so it removes cross-store crash cases. Cost: history scans compete with the control plane, and raw bytes bloat the database.
- Result: keep separate planes. Authority stays in PostgreSQL. Artifacts are write-once files. Parquet history is derived and rebuildable.
- Required order: stage, fsync, atomic rename, digest verify, then DB commit that references the artifact. Orphans are safe. Dangling references are not. Check the digest again at publication.
- Risk: DuckDB reads Parquet while a compaction rewrites it. Control: partitions are immutable. A manifest row (in PostgreSQL) lists the visible partitions. Compaction creates new files and swaps the manifest.
- Risk: restore mismatch (DB newer than artifacts, or the reverse). Control: a backup manifest pairs a DB backup LSN with an artifact inventory digest. The restore procedure verifies every referenced digest before the system serves.
- Change trigger: measured scan contention that isolation of roles and resource limits cannot fix. Then evaluate a separate analytical replica.

### 4. Single release authority and state machine (ADR-0004)

- Failure cases to model: approve versus reject race, approval after supersession, approval of a stale base, expired lease with late write, crash after commit before dispatch, lost acknowledgement after target effect, dependent delta after rejection.
- Control: one table holds the batch state with a version column. Every transition is one `UPDATE ... WHERE state=$old AND version=$v`. The approval transaction writes the decision, the new state, the release plan and the outbox row together. No network call occurs inside it.
- Control: the publisher uses a fencing token from a lease row. Target operation IDs derive from (release ID, operation index, payload digest).
- Control: ambiguous delivery moves the batch to `uncertain`. Only readback or an authenticated receipt moves it forward. No automatic retry.
- Model: a TLA+ spec checked with TLC (tla2tools 1.7.4 present, O). Conformance: a model-based test drives the real PostgreSQL implementation with the same action traces.
- Open risk: a PostgreSQL administrator can alter rows. Control: separate roles, append-only audit by privilege, off-host backup. Administrators remain in the trusted base (stated in the threat model).
- Urgent revocation: a separate scoped path with its own role, its own audit class and a policy limit to revoke-only operations. It cannot release a candidate batch. This needs its own ADR in M1.

### 5. Authentication and tenant isolation (ADR-0005)

- Failure cases: connection pool reuse leaks a tenant setting, table owner bypasses RLS, `pg_dump` bypasses RLS, a service account holds `BYPASSRLS`, a foreign key crosses tenants.
- Controls: `SET LOCAL app.tenant` inside each transaction (never session-level), pool reset check, runtime roles that do not own tables, `FORCE ROW LEVEL SECURITY`, composite (tenant_id, id) foreign keys, a separate backup role, tests through direct SQL and through the API.
- Probe O: a non-owner role sees 0 rows when the tenant setting is missing.
- Keycloak: Apache-2.0 (D, GitHub metadata). Java 25 support is U. Alternative if Keycloak fails on this host: a minimal local OIDC test issuer used only in tests, labeled as a test fixture. Integrated acceptance still needs real OIDC.

### 6. ML and evaluation (ADR-0006)

- Weak points found in the evidence: Suite A missed all 7 gradual-corruption days. Detector ranking changed between suites (Suite B). The 1M run timed out with no result. Small calibration sets saturate ranks.
- Controls: persistent-state detectors (CUSUM/EWMA and anchor comparison) are required in M3 and have a separate acceptance test. Calibration reports rank resolution and support. Cold cohorts abstain, which holds the batch.
- Evaluation: freeze splits, features and criteria before new test outcomes. Matched hold budgets. Fresh held-out seeds after any test-informed change.
- Isolation Forest is a challenger. No champion is chosen now.
- Limit: synthetic data cannot show real-world prevalence or intent. Reports must say so.

### 7. Delivery and mock IGA (ADR-0007)

- Control: the mock HR and mock IGA run as separate OS processes with separate credentials. The effect ledger belongs to the mock IGA and is read by an independent oracle in tests.
- Impact estimator: it reads policy data and the approved base only. It has no target credential. If the IGA offers a preview call, treat it as a possible side effect until the call is shown to be read-only.
- midPoint: EUPL-1.2 code (copyleft, D). Running it unmodified as a separate service is a different matter from linking it. Legal review is the owner's. Only a development tag was seen. Result: real-IGA validation is marked BLOCKED until a supported release, license position and isolation plan exist. Mock results never count as real-IGA proof.

### 8. Runtime and toolchain (ADR-0008)

- Python 3.14 resolves for the whole candidate stack (O, dry run). Import and wheel health is U until M1.
- No Docker or Podman, no root (O). OCI packaging is conditional. Local deployment uses user processes with a documented start/stop script.
- A deployment script must refuse to run services as root and must keep each role's credentials in separate files with mode 0600.

## Cross-cutting counterexamples to turn into tests

1. Two reviewers approve and reject the same batch at the same instant.
2. Approval commits, the process dies before the outbox dispatch, then restarts twice.
3. Artifact file is replaced after assessment with different bytes of the same size.
4. A partial snapshot lacks 5% of rows and the scores look normal.
5. A reorg and a mapping bug produce identical rows. Only independent authorization separates them.
6. The mock IGA returns 202 and applies the change 30 seconds later. The publisher times out first.
7. A restore brings the DB back 10 minutes while the IGA already applied a release.
8. A pooled connection serves tenant A after tenant B with no reset.
9. A rejected batch is the base of the next delta.
10. A trainer reads a quarantined batch.

## Residual risks

- No independent review yet.
- The formal model covers only the modeled actions.
- Zero observed leaks in finite tests is not universal proof.
- Synthetic organizations may not match real HR data.
- Host has 12 cores and 15 GiB RAM. The 1M-row full-snapshot tier may exceed it. Record the result as measured or blocked.
