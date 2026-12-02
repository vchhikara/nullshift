## 12. Build-versus-reuse analysis

| Capability | Reuse | Original work and reason |
|---|---|---|
| HR transport, auth, JSON schema | HTTP clients, OIDC/TLS libraries, JSON Schema [S08] | Snapshot/delta contracts, cursor consistency and identity-specific invariants |
| Transactional state and audit | PostgreSQL [S03] | Approval/effect state machine, tenant isolation, provenance and access model |
| Dataframe and numeric statistics | Mature numeric libraries, scikit-learn, statsmodels, PyOD/River | Domain feature construction, cohort conditioning, fitting and validation strategy |
| Data-quality rules | GX Core or Soda Core [O01] [O02] | Identity semantics, severity, complete-batch gate, missingness decisions |
| Model storage | Versioned files/object store, lockfiles, registry patterns | Training data admission, reproducibility, promotion/reversion and policy binding |
| Workflow | SQL worker or Temporal | Authenticated review, four-eyes policy, release/reject semantics, reconciliation |
| Messaging and distributed compute | Kafka/Flink only where justified | Tenant/source ordering, seals, approved topic isolation, idempotency and contracts |
| Role evaluation and provisioning | Existing IGA or midPoint stock connector | Approved source adapter and dry-run impact interface; mock for testing |
| UI | Existing UI frameworks and accessibility primitives | Evidence presentation, redaction, stale-approval protection and reason capture |

Do not rebuild an IGA, consensus protocol, cryptographic library, dataframe engine, general-purpose anomaly framework or BPMN runtime. There is no demonstrated reason to write new core unsupervised algorithms before testing established ones. A custom domain-specific admission service is justified because the public product evidence does not establish the complete chain. Its code can be modest relative to enterprise IGA, but assurance and evaluation are substantial. Cost comparison is qualitative: local CPU/storage/time are finite; software can be free without operations being free. Adding commercial tools to a prototype would reduce reproducibility and violate the no-purchase constraint; no commercial subscription is necessary.

**Phased engineering effort (relative, not observed estimates):** (1) build source manifest, immutable staging, mock target, audit, fail-closed gate and adversarial integration tests; (2) implement baselines and synthetic generator, chronological validation and evidence UI; (3) add reviewed impact logic and controlled retraining; (4) evaluate real stock midPoint integration and failure recovery; (5) scale only after profiling. Safety acceptance gates each phase. A solo developer can implement and demonstrate these bounded capabilities; production reliability, compliance assurance, independent security review and vendor-specific integration across arbitrary enterprises require additional evidence and usually additional roles. No timetable or budget is inferred.

