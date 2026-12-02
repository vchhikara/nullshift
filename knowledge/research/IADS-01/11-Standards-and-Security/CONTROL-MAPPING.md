# Standards, control mapping and security boundaries

Candidate mapping, not an audit, legal opinion or compliance claim. Use authoritative source versions in registry. ISO normative text not acquired; no clause-level certification claims.

| Reference | Relevance to NullShift | Proposed evidence/control |
|---|---|---|
| S01 NIST SP 800-205 | Attribute assurance and management | Source authority, freshness, veracity, schema and controlled changes |
| S02 NIST SP 800-162 | Attributes are inputs to authorization decisions | Stage and simulate attribute-based policy consequences; version policy |
| S03 NIST SP 800-53 rev 5 | Account and role management (AC-2), separation/least privilege (AC-5/AC-6), logging and protection (AU-2/AU-9/AU-12), change control (CM-3), integrity/input validation (SI-7/SI-10), backup/recovery (CP-9/CP-10), incident handling (IR-4), termination/transfer (PS-4/PS-5) | Scoped service/reviewer roles, immutable approval and effect ledger, tested replay, protected data, controlled model revisions; check exact control text in applicable baseline |
| S04 NIST AI RMF 1.0 | Govern/Map/Measure/Manage | Named ownership, error-cost analysis, validation, model/version evidence and rollback |
| S05/S06 IETF SCIM | Identity schema and HTTP protocol semantics | Explicit attribute updates, version handling, capability discovery, partial failure reconciliation |
| S07/S08 OpenID SSF/CAEP | Shared security signals and downstream session/access response | Optional interface after verified identity risk/change; not a replacement for pre-ingestion quarantine |
| S09 ISO 27001 | ISMS risk management | Map to organization's control framework; acquire authorized normative text |
| S10 ISO 8000-1 | Data quality concepts | Data quality ownership and consistent semantics |
| S11 ISO 42001 | AI management system | Model governance documentation and oversight |
| S12 OWASP API Top 10 | Authorization, resource exhaustion, inventory and unsafe API consumption | Per-tenant authorization, field-level access, quotas, schema validation, service authentication, secure response handling |
| S13 MITRE T1098 | Account manipulation as a threat | Evaluate malicious attribute/role manipulation scenarios without assuming accidental events are attacks |

## Security model
Trust boundaries HR/source → ingress → raw staging → normalization/features → scoring → review → release → IGA/targets. Verify source credentials using scoped service identities and secure transport; avoid secrets in records/logs; enforce tenant-scoped authorization at every boundary. Restrict access to raw employee attributes and approval evidence, encrypt storage and backups, apply data minimization/retention/deletion policy, audit reads and writes. Hashing employee identifiers alone is not anonymization. Protect model artifacts and calibration datasets against modification, maintain signing or integrity evidence as appropriate. Require evidence on source integrity and change authority, not just a statistically plausible payload. Separate service roles, prevent replay, protect bulk APIs and reviewer endpoints, limit quotas, ensure availability under abusive or accidental loads. Operational error, insider manipulation, compromised connector, model poisoning and reviewer compromise are distinct threat hypotheses. Private/non-commercial purpose does not confer rights to proprietary or confidential employee datasets. Consult jurisdictional data protection and organizational policies before real-data experiments.
