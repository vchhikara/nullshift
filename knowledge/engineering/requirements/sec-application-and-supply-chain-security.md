## SEC - application and supply-chain security

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| SEC-01 | Threat model covering source forgery, replay, payload tampering, insider review abuse, connector bypass, model poisoning, audit compromise, cross-tenant reads, DoS and ambiguous delivery | Threat-to-control-to-test mapping; independent adversarial review with fixes and residual risks |
| SEC-02 | Established OIDC/OAuth authentication for reviewers, server-side role/tenant/domain policies, scoped nonroot service identities and least privilege, network/credential separation; no trusted arbitrary actor headers in integrated demo | Real authenticated negative tests, role and tenant confusion, direct target/candidate bypass denied, token expiry and audience/issuer validated |
| SEC-03 | Secrets isolated from code/logs/artifacts; TLS as appropriate; data minimization, restricted storage, redacted telemetry/evidence, retention/erasure policy compatible with audit | Secret scan, sample log/evidence redaction, cross-tenant/role artifact permission tests, verify deployment bind/exposure and retention controls |
| SEC-04 | Input and API hardening: parameterized queries, bounded parsing/decompression, SSRF/XSS/CSRF protection as relevant, secure model loading, rate limits | Fuzz/malformed/oversize and negative security tests; no arbitrary remote URLs or unsafe deserialization |
| SEC-05 | Locked dependencies/digests, license provenance, SBOM, dependency and container vulnerability review, verified build sources, migration and release rollback | Real scan results with scope/tool versions and remediations; no unaddressed critical exposure for production claim, documented limitations; no compliance certification claim |
| SEC-06 | Append-only audit with independent protection/backup; retain authorization, digests, versions, receipt lineage and amendments; incident response | Attempt unauthorized audit mutation, verify history and recovery; test compromised-source/model/approval runbooks; no claim hash chain prevents administrator compromise |

