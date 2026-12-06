<p align="center">
  <img src="docs/assets/banner.png" alt="NullShift. Adaptive Identity Integrity. Human-Authorised Access Changes." width="100%">
</p>

<p align="center">
  <strong>Adaptive Identity Integrity. Human-Authorised Access Changes.</strong><br/>
  An intelligent admission control layer that safeguards identity governance from anomalous HR data.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white" alt="Python 3.14">
  <img src="https://img.shields.io/badge/Review%20UI-Rust-DEA584?logo=rust&logoColor=black" alt="Rust review UI">
  <img src="https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 18">
  <img src="https://img.shields.io/badge/Sign--in-Keycloak%20OIDC-4D4D4D" alt="Keycloak OIDC">
  <img src="https://img.shields.io/badge/Status-engineering%20assessment-orange" alt="Engineering assessment">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License"></a>
</p>

## Intelligence at the Identity Governance Boundary

A single incorrect HR data feed can trigger thousands of unintended identity changes, granting inappropriate privileges, revoking legitimate access and disrupting organisational hierarchies across an enterprise.

**NullShift intercepts these changes before they reach the identity governance platform.**

Positioned between an HR system and an Identity Governance and Administration (IGA) platform, NullShift combines adaptive anomaly detection, identity-specific validation and controlled human authorisation within a dedicated admission layer.

Incoming batches are sealed, assessed against historical organisational behaviour and placed into a controlled holding state. Authorised reviewers investigate the proposed changes, examine the supporting evidence and determine whether the batch should proceed. Independent approval is required before delivery to the downstream IGA.

Every batch remains under explicit human control, regardless of its anomaly score. System failures, incomplete assessments and uncertain delivery outcomes cannot bypass the approval boundary.

Developed as a private engineering assessment, NullShift explores how machine learning, transactional integrity and identity security can work together to reduce the risks associated with automated identity lifecycle management.

---

## Review Experience

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/evidence/rune-ui/light-list.jpg" width="100%"><br/><sub>Held batches</sub></td>
    <td align="center" width="33%"><img src="docs/evidence/rune-ui/detail.jpg" width="100%"><br/><sub>Batch detail</sub></td>
    <td align="center" width="33%"><img src="docs/evidence/rune-ui/light-confirm-approve-keyboard-focus.jpg" width="100%"><br/><sub>Confirm approval</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/evidence/rune-ui/light-decision-log.jpg" width="100%"><br/><sub>Decision log</sub></td>
    <td align="center" width="33%"><img src="docs/evidence/rune-ui/stale-refusal.jpg" width="100%"><br/><sub>Stale assessment refused</sub></td>
    <td align="center" width="33%"><img src="docs/evidence/rune-ui/mobile-dark-decision.jpg" width="100%"><br/><sub>Phone, dark theme</sub></td>
  </tr>
</table>

The screenshots capture the Rust-based review interface.

The review workspace gives identity governance teams visibility into incoming changes before those changes affect downstream access.

- Investigate held batches with anomaly scores and supporting explanations.
- Examine previous and proposed identity attribute values.
- Recommend batches for approval through an authorised reviewer role.
- Approve recommendations through an independent approver role.
- Reject suspicious or invalid batches.
- Inspect the history of recorded decisions.
- Identify stale assessments that require reevaluation.

---

## Why NullShift?

Identity governance platforms depend on the integrity of their upstream data. An incorrect designation, employment status or organisational mapping can propagate into access provisioning, entitlement assignments and identity lifecycle workflows.

Consider an organisation where a faulty HR configuration suddenly changes the designations of 1,000 employees. An automated identity governance workflow may interpret those records as legitimate changes and initiate widespread access modifications.

NullShift introduces a dedicated security checkpoint before that propagation occurs.

Its detection mechanism evaluates incoming changes in the context of historical behaviour within the relevant organisational domain. Suspicious patterns become visible to reviewers while the underlying batch remains isolated from downstream processing.

Six architectural guarantees govern how changes move through the system.

| Architectural guarantee                   | Protection provided                                                                                                                | Enforcement mechanism                                          |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| Explicit release authorisation            | Every downstream change requires a durable decision bound to the exact batch, its generation and the assessment that evaluated it. | PostgreSQL constraints, transactional outbox and safety tests. |
| Separation of detection and authorisation | Machine learning informs decisions while release authority remains with authorised personnel.                                      | Independent assessment and delivery paths.                     |
| Fail-closed execution                     | Timeouts, unavailable services, incomplete evidence and worker failures preserve the holding state.                                | Failure-handling mechanisms and process termination tests.     |
| Reconciled delivery                       | Ambiguous delivery outcomes are investigated before further action, preventing blind resubmission.                                 | Publisher, reconciler and transactional outbox.                |
| Separation of duties                      | A reviewer cannot approve their own recommendation.                                                                                | Database and API-level role enforcement.                       |
| Tenant isolation                          | Each tenant operates within its own data-access boundary.                                                                          | PostgreSQL row-level security.                                 |

Further architectural assumptions and security boundaries are documented in the [threat model](docs/threat-model/threat-model.md).

---

## Core Capabilities

### Adaptive anomaly detection

Organisations have different patterns of workforce activity. A volume of designation changes that is routine within one organisation may be highly abnormal within another.

NullShift evaluates incoming batches against the historical behaviour of their organisational domains, providing anomaly scores informed by previous identity changes.

Domain-specific checks supplement the model to identify patterns associated with potentially dangerous HR data.

### Identity-aware validation

Generic anomaly scores provide limited context when identity attributes carry operational and security consequences.

NullShift incorporates six detection families focused on the structure and behaviour of identity data.

| Detection family                  | Risk addressed                                                                        |
| --------------------------------- | ------------------------------------------------------------------------------------- |
| Bulk designation changes          | Incorrect promotions or designation assignments affecting large employee populations. |
| Correlated organisational changes | Unexpected, coordinated movement of employees across departments.                     |
| Privileged exposure               | Designation transitions that cross privilege boundaries.                              |
| Mass employment status changes    | Widespread, unexpected termination or employment status updates.                      |
| Organisational graph corruption   | Missing managers, self-referencing relationships and management hierarchy cycles.     |
| Source mapping changes            | Changes to source title schemes that can affect downstream identity interpretation.   |

When a detection family triggers, the assessment router retains the batch and records the triggering evidence in the audit log.

### Explainable assessment

Reviewers can inspect the anomaly score, the reasons a batch was flagged and the proposed changes at the identity level.

This gives decision-makers access to the underlying evidence supporting an assessment, including previous and proposed attribute values.

### Controlled batch admission

Every incoming batch is sealed before assessment. Its fingerprint identifies the exact contents evaluated by the detection system.

Release requires a recorded recommendation and independent approval. Both decisions are tied to the sealed batch and its applicable assessment context.

### Transactional delivery and reconciliation

Approved batches enter a PostgreSQL-backed transactional outbox. Dedicated publisher and reconciler workers manage delivery and downstream confirmation.

When a delivery outcome is uncertain, NullShift records the ambiguity and requires investigation before another delivery attempt can proceed.

---

## Architecture

NullShift separates ingestion, assessment, governance and delivery into distinct architectural responsibilities.

```mermaid
flowchart LR
    HR["HR system<br/>(source)"]

    subgraph NS["NullShift"]
        Ingest["Ingest<br/>fetch + integrity checks"]
        Seal["Seal<br/>freeze the batch<br/>and its fingerprint"]
        Assess["Assess<br/>score + family checks"]
        Held["HELD<br/>nothing leaves"]
        Review["Review screens<br/>Python + Rust"]
        Outbox["Outbox<br/>PostgreSQL"]
        Pub["Publisher worker"]
        Rec["Reconciler worker<br/>reads back"]

        Ingest --> Seal --> Assess --> Held --> Review
        Review -->|"recommend + approve"| Outbox
        Outbox --> Pub
        Rec -.-> Outbox
    end

    IGA["IGA"]
    HR --> Ingest
    Pub --> IGA
    IGA -.-> Rec
```

PostgreSQL maintains operational state, tenant boundaries and durable governance decisions. Write-once artifact files preserve the supporting data used throughout the assessment process.

Authentication is managed through Keycloak using OpenID Connect. Each authenticated identity operates within an assigned tenant, domain scope and role.

### Technology Stack

| Technology                | Responsibility                                                                                    |
| ------------------------- | ------------------------------------------------------------------------------------------------- |
| Python 3.14               | Data ingestion, anomaly detection, training, governance, impact assessment and delivery services. |
| Rust                      | Dedicated review interface.                                                                       |
| PostgreSQL 18             | Persistent state, transactional outbox, decision integrity and tenant isolation.                  |
| Keycloak / OpenID Connect | Authentication and role-based access.                                                             |
| TLA+                      | Formal modelling of system behaviour.                                                             |
| uv                        | Python dependency management and reproducible environments.                                       |
| Cargo                     | Rust dependency management, compilation and testing.                                              |

The repository also includes mock HR and IGA services, an independent audit store, operational tooling and integration tests backed by PostgreSQL.

---

## From HR Data to Authorised Delivery

```mermaid
sequenceDiagram
    participant H as HR system
    participant N as NullShift
    participant R as Reviewer
    participant A as Approver
    participant I as IGA

    H->>N: Batch of changes
    N->>N: Seal, check, score
    N-->>R: Batch HELD
    R->>N: Recommend (exact fingerprint)
    A->>N: Approve (a different person)
    N->>N: Record the decision
    N->>I: Publish through the outbox
    I-->>N: Read back and confirm
```

### 01. Ingest and seal

NullShift retrieves incoming batches from the HR source and performs integrity checks before anomaly detection begins.

Accepted input is sealed with a fingerprint, establishing an immutable representation of the batch being assessed.

### 02. Assess

The detection model evaluates the batch against the historical behaviour of its domain. Identity-specific detection families examine changes that may indicate upstream configuration errors, unexpected organisational activity or invalid relationships.

Assessment results and triggering evidence are recorded for investigation.

### 03. Investigate

Reviewers access held batches through the Python or Rust review interface. Both interfaces use the same underlying API.

Each batch can be examined alongside its proposed identity changes, anomaly score, assessment status and decision history.

Stale assessments require reevaluation before approval can proceed.

### 04. Authorise

The reviewer recommends a batch. A separate authorised approver makes the approval decision.

Every release decision binds:

- The exact sealed batch fingerprint.
- The base generation.
- The source and domain order.
- The assessment version.
- The model version.
- The feature version.
- The policy version.

A change to any of these invalidates the applicability of the existing decision.

### 05. Deliver and reconcile

Approved batches enter the transactional outbox. Delivery is coordinated through a publisher lease scoped to each domain.

The reconciler reads the downstream IGA state after delivery to confirm the result.

Uncertain outcomes are recorded for human investigation. Automatic blind retries are prohibited.

---

## Detection Performance

NullShift's detection mechanisms have been evaluated using a synthetic company twin designed to represent normal workforce activity and abnormal identity change scenarios.

The second fresh evaluation draw covered 14 configurations and 1,100 normal days.

| Evaluation metric                       | Observed result                                |
| --------------------------------------- | ---------------------------------------------- |
| Detection across anomaly families       | Five of six families detected every fault day. |
| Mapping change detection                | 128 of 129 fault days detected.                |
| False holds on normal days, live path   | 11.3%                                          |
| False holds on normal days, stream path | 6.8%                                           |

The results reflect a deliberate security preference: missed anomalies carry greater significance than unnecessary holds.

A false hold introduces additional review work while keeping the batch isolated. A missed anomaly reduces the effectiveness of the detection layer, although the mandatory human authorisation boundary continues to apply.

These results are specific to synthetic evaluation conditions. Performance on real organisational HR data remains unverified.

---

## Security by Architecture

NullShift treats the admission boundary as a security-critical component of identity governance.

### Decision integrity

Every release requires a durable authorisation record associated with the exact sealed payload and its assessment context.

An approval issued for one batch cannot authorise another batch.

### Independent human authorisation

The recommendation and approval responsibilities are assigned to separate identities.

Both the database and the API enforce separation of duties, preventing reviewers from approving their own recommendations.

### Tenant-level data protection

PostgreSQL row-level security enforces tenant boundaries at the database level. Authenticated users receive tenant, domain and role information through their identity tokens.

### Fail-closed behaviour

Unavailable detectors, failed workers, missing evidence, timeouts and dead-letter conditions retain the batch in a held state.

The assessment system has no authority to initiate downstream delivery independently.

### Secrets and artifact protection

Secrets are stored outside Git in `var/secrets` with file permissions set to `0600`.

Stored artifacts are encrypted at rest.

### Auditability and operational recovery

The operational architecture includes:

- An audit log with an independent audit store and verification tooling.
- Backup, restore and point-in-time recovery drills.
- Alerts and operational metrics.
- Documented operational and recovery procedures.

See the [operational runbooks](runbooks/README.md) for further details.

---

## Quick Start

Run NullShift locally to explore batch assessment, identity change investigation and independent approval.

The development environment requires a single Linux computer and supports installation without root access or Docker.

### Requirements

- `uv`
- Rust with `cargo`
- `curl`

### 1. Prepare PostgreSQL and install dependencies

Run the following commands from the repository root.

```bash
scripts/pg/pg.sh install     # once: unpack PostgreSQL 18 without root
scripts/pg/pg.sh init        # once: create the cluster, roles and secrets in var/secrets
uv sync                      # Python packages, locked
```

### 2. Launch the development stack

```bash
scripts/dev.sh start --ui
```

This starts PostgreSQL, Keycloak, the demonstration data, the Python review application and the Rust review interface.

Access either review interface:

| Interface               | Local address                                                  |
| ----------------------- | -------------------------------------------------------------- |
| Rust review interface   | [http://127.0.0.1:8500/batches](http://127.0.0.1:8500/batches) |
| Python review interface | [http://127.0.0.1:8400/batches](http://127.0.0.1:8400/batches) |

### 3. Explore the approval workflow

The demonstration environment includes two users:

| User   | Role     |
| ------ | -------- |
| `rita` | Reviewer |
| `alan` | Approver |

Generated passwords are available locally:

```bash
cat var/secrets/kc_users
```

1. Sign in as `rita`.
2. Open a held batch and examine its assessment.
3. Select **Recommend approval**.
4. Sign out and sign in as `alan`.
5. Open the same batch, select **Approve** and confirm the decision.

The demonstration environment does not start the delivery workers. Approved batches remain in the transactional outbox.

### Manage the development environment

Check the status of running services:

```bash
scripts/dev.sh status
```

Stop the development stack:

```bash
scripts/dev.sh stop
```

Stop the stack and PostgreSQL:

```bash
scripts/dev.sh stop --db
```

---

## Threat Model

NullShift is designed to reduce exposure to:

- Incorrect, corrupted or poisoned HR batches reaching downstream identity governance workflows.
- Unilateral approval of identity changes.
- Unauthorised cross-tenant data access.
- Duplicate delivery following ambiguous downstream responses.

The current security boundary assumes a trusted host and trusted application source.

Protection against the following remains outside the scope of the assessment:

- An attacker with root access to the host.
- Malicious modifications to NullShift's source code.
- Vulnerabilities within PostgreSQL, Keycloak, Python, Rust or other dependencies.
- Security and operational faults originating within a real IGA product.

Testing against a real IGA product has not been completed.

The complete security assumptions, threat boundaries and mitigation details are available in the [threat model](docs/threat-model/threat-model.md).

---

<details>
<summary><strong>Repository Architecture</strong></summary>
<br/>

```text
NullShift/
├── src/nullshift/        Python: ingest, detect, impact, review, training, delivery, control
├── ui-rs/                Rust review screen
├── services/             mock HR, mock IGA, audit store
├── migrations/           database migrations
├── scripts/              dev stack, evaluation, mutation check, drills
├── tests/                real PostgreSQL, separate mock processes
├── formal/               TLA+ model
├── deploy/               sign-in setup and deploy files
├── runbooks/             operator procedures
├── docs/                 ADRs, evidence, threat model, operator guide
├── knowledge/            research baseline (read only)
├── PLAN.md               living plan
├── Progress.md           state and results
├── CONTRIBUTING.md       how to contribute
└── LICENSE               MIT License
```

</details>

---

## Engineering Verification

NullShift includes automated tests, integration environments, formal models and operational verification procedures for examining its behaviour under normal and failure conditions.

The test environment uses PostgreSQL alongside independently running mock HR and IGA processes.

### Run the verification suite

```bash
scripts/pg/pg.sh start

uv run pytest tests -q

uv run ruff check scripts tests src && uv run mypy

(cd ui-rs && cargo test)

uv run python scripts/mutation_check.py
```

Start the development stack with `scripts/dev.sh start` before running the Rust tests.

The mutation-checking procedure deliberately breaks individual safety rules to verify that the corresponding tests detect those violations.

Latest full run on 2026-12-06: 815 tests passed and 2 were skipped (a long memory test and a test that needs private seeds). The mutation check holds 136 entries. Each entry breaks one rule in the source, and the tests must fail.

Current test counts, verification results and supporting evidence are maintained in the [production readiness assessment](docs/evidence/production-readiness.md).

---

## Documentation

| Area                                  | Resources                                                                                                                             |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Review and approval                   | [Operator Guide](docs/operator-guide.md), [Glossary](docs/glossary.md)                                                                |
| Deployment and operations             | [Runbooks](runbooks/README.md), [Deployment Guide](runbooks/deployment.md)                                                            |
| Architecture and development          | [Documentation Index](docs/README.md), [Project Plan](PLAN.md), [Engineering Progress](Progress.md), [Safety Invariant](docs/safety-invariant.md) |
| Security and architectural guarantees | [Threat Model](docs/threat-model/threat-model.md), [Detailed Plan, Section 8](docs/plan-detail.md)                                    |
| Verification and readiness            | [Production Readiness Assessment](docs/evidence/production-readiness.md)                                                              |
| Outstanding engineering work          | [Gap Register](docs/review/gap-register-2026-12-05.md)                                                                                |

---

## Current Scope and Limitations

NullShift is a private engineering assessment exploring adaptive identity anomaly detection, controlled admission and secure downstream delivery.

### Downstream IGA integration

Current integration testing uses a mock IGA platform. Validation against a stock IGA product remains blocked.

See [Real IGA Integration Status](docs/evidence/real-iga-blocked.md).

### Real-world detection performance

All reported detection results originate from a synthetic company twin.

Evaluation on real HR data is required to establish practical detection performance, review workload and behaviour under organisation-specific conditions.

The second fresh evaluation draw contains one accepted missed fault day. The router's margin rule also produces a margin of zero when the tuning data separates perfectly.

### Authentication deployment

Keycloak currently runs in development mode. Production authentication configuration requirements are documented in the [deployment runbook](runbooks/deployment.md).

### Infrastructure hardening

Hardware-backed key management, write-once infrastructure for the independent audit store and platform-level worker memory and execution-time limits remain open engineering items.

Their status is documented in the [gap register](docs/review/gap-register-2026-12-05.md).

## License

NullShift is released under the [MIT License](LICENSE). To contribute, read [CONTRIBUTING.md](CONTRIBUTING.md). To report a vulnerability, read [SECURITY.md](SECURITY.md).

---

<p align="center">
  <img src="docs/assets/logo.png" alt="NullShift logo" width="96"><br/>
  <strong>NullShift</strong><br/>
  Adaptive detection. Verifiable decisions. Controlled identity changes.
</p>

<p align="center">
  Private Engineering Assessment · Identity Security · Applied Machine Learning
</p>
