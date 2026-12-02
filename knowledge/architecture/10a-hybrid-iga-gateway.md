## 10. Composable solution architectures

All three architectures use one release authority. In each, "integration compatibility" means documented interfaces with compatible semantics that still require contract testing; no integration has been executed in this study. The three approaches are alternatives, not three successive mandatory deployments. The private project uses synthetic HR data and local targets exclusively. No commercial product purchase, subscription or trial is required or authorized.

### 10.1 A: Existing IGA with an external detection and quality gateway

**Best for:** an organization that already owns a suitable IGA and wants to preserve its roles, approval policies, identity correlation and provisioning connectors. The commercial products are architectural references, not procurement recommendations.

```mermaid
flowchart LR
  HR[HR REST API] --> AD[Read-only source adapter]
  AD --> ST[(Immutable staged batches)]
  ST --> DQ[Contract validation and statistical ML]
  DQ --> IM[Read-only IGA policy impact estimate]
  IM --> G{Release policy}
  G -->|Hold| RV[Review portal and evidence]
  RV -->|Reject| AR[(Audit and retained evidence)]
  RV -->|Approve exact batch| PUB[Approved-only source gateway]
  G -->|Pass| PUB
  PUB --> IGA[Existing IGA]
  IGA --> TS[Target systems]
  IGA --> RC[Provisioning and aggregation receipts]
  RC --> AR
```

| Component | Selection and responsibility | Evidence and qualification |
|---|---|---|
| Source adapter | HR REST pull, cursor and snapshot manifest, source authentication | Custom; depends on HR API snapshot semantics |
| Stage and decision | PostgreSQL + immutable payload files or relational rows; serializable admission, audit, outbox | Local transaction semantics [S03]; external effects remain asynchronous |
| Quality | GX Core or direct schema/range checks; optional existing data observability service | GX checkpoints [O01]; Monte Carlo pipeline circuit breakers [A03] are a precedent, not a requirement |
| Detection | Local model service; per-tenant/cohort count, distribution, transition and row features | River/PyOD/statistical foundations [O03] [O04] [R01] [R02] |
| IGA interface | Approved snapshot via existing stock REST/SCIM/CSV connector or gated push to inbound API | Omada connector docs [D37], Entra bulk API [D10], midPoint connector/resource docs [D16] establish candidate interfaces only |
| Review and release | Custom API + local reviewer UI; IdP-backed RBAC; two-person approval for critical changes | Use native IGA approvals only if they bind the exact payload before mutation |
| Defense in depth | Existing IGA source import safeguards or predictive limits | Omada [D01] [D02], Veza [D04], SailPoint IIQ [D06] |

**Integration contract:** An existing direct HR connector must be disabled or redirected by authorized administrators in a real deployment; identity mapping and matching IDs must remain stable. In the private prototype, configure only a local sandbox target. For pull-based IGA, expose only the last authorized complete snapshot, pin its generation for all pages, and retain prior generations long enough for retries. On rejection, never expose a partial or empty full snapshot. For push, do not emit any operation until the batch is approved and commit a release record first. Split into API-sized chunks only after approval. Preserve complete lineage between release, chunk and downstream request. A 202 response is not a provisioning receipt. Verify status using the target's documented logs/query APIs and reconcile ambiguous outcomes.

**Missing work:** source-to-IGA attribute mapping, completeness proof, decision/model code, impact estimation, reviewer UI, exact release binding, idempotency and reconciliation. No vendor documents the proposed end-to-end integration. The IGA remains authoritative for access policy and effects; the gateway is authoritative for admission. Complexity **moderate to high**: adapter changes and integration tests dominate when IGA is already deployed. Operations include local DB backups, HA review service, certificate rotation, monitor lag and source reconciliation. Commercial licensing/quotas and access to a test tenant are conditional; use synthetic mock and an OSS target for this project instead.

