## 4. Industry landscape

```mermaid
flowchart LR
  HR[Authoritative HR source] --> ING[Ingestion and normalization]
  ING --> ST[Sealed batch and candidate state]
  ST --> DQ[Integrity and adaptive detection]
  DQ --> G{Pre-provisioning decision}
  G -->|Hold| Q[Quarantine and review]
  Q -->|Authorized release| P[Approved publication]
  G -->|Policy allows| P
  Q -->|Reject| R[Retained evidence; no delivery]
  P --> IGA[IGA identity and role policies]
  IGA --> TARGET[Downstream systems]
  TARGET --> AUD[Receipts and reconciliation]
  AUD --> BASE[Validated history and models]
  BASE --> DQ
```

The industry has several overlapping but non-equivalent layers:

| Category | Observes | Typical timing | Relevant examples | Limitation for NullShift |
|---|---|---|---|---|
| IGA/identity lifecycle | Authoritative identity data, assignments, JML events | Ingestion, policy evaluation and provisioning | Omada, SailPoint, midPoint, Veza, Entra, Saviynt | Best context for access effects; native guards often fixed or scoped |
| Identity observability | Identity data across sources and graph relations | Collection, inspection and remediation | Radiant Logic | Usually findings/remediation; a mandatory upstream barrier must be demonstrated |
| ITDR / suspicious authentication | Sessions, compromised accounts, auth risk | During/after login or security events | Entra ID Protection, Okta risk features | Different unit, semantics and labels; cannot prove HR data correctness |
| Access analytics / role mining | Entitlement patterns and peer membership | Recommendations/certification | IGA access outliers | Entitlement atypicality is not the same as faulty authoritative data |
| Data quality / observability | Schema, completeness, volume, distribution | Batch or streaming checks | Monte Carlo, Anomalo, Bigeye, Soda, GX | Generic semantics; a monitored table does not itself enforce IGA isolation |
| Anomaly / telemetry ML | Numeric time series, multivariate features | After collecting metrics or rows | Datadog, Elastic, Splunk, River, PyOD | Useful scoring primitives; missing domain semantics and release control |
| Event/streaming infrastructure | Ordered records, windows, state, checkpoint | Before/during/after transformations | Kafka, Flink | No inherent business-level quarantine or atomic external IGA effect |
| Workflow engines | Durable state, tasks, timers, approvals | Orchestration/control plane | Temporal, Camunda | No identity detection logic; authorization and effect idempotency still required |

The critical boundary is the arrow into IGA, not simply creation of an alert. A solution may prevent target provisioning yet still mutate IGA state, which can trigger unrelated workflows or future jobs. Evaluate both boundaries explicitly.

