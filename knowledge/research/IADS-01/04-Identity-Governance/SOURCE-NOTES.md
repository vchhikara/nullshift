# Source notes: Identity Governance

Original research notes based on observed abstracts, metadata, repository pages or official documentation, not a claim of full-text peer review. IDs resolve in the [source registry](../15-Source-Registry/SOURCE-REGISTRY.csv).

## S05 — System for Cross-domain Identity Management: Core Schema

IETF · 2015-09 · [RFC 7643](https://datatracker.ietf.org/doc/rfc7643/)

**Evidence:** official spec. **Relevance:** User attributes, enterprise extension, manager reference and schema semantics. **Limitations:** HR source may not expose SCIM; schema validation does not detect statistical anomalies. **Rights:** IETF Trust rights; link only.

## S06 — System for Cross-domain Identity Management: Protocol

IETF · 2015-09 · [RFC 7644](https://datatracker.ietf.org/doc/rfc7644/)

**Evidence:** official spec. **Relevance:** REST operations, optional bulk, PATCH and versioning; affects replay and reconciliation. **Limitations:** Bulk is not necessarily atomic; check service-provider configuration. **Rights:** IETF Trust rights; link only.

## I01 — What is HR-driven provisioning?

Microsoft Learn · Living documentation · [Entra provisioning](https://learn.microsoft.com/en-us/azure/active-directory/app-provisioning/what-is-hr-driven-provisioning)

**Evidence:** official page. **Relevance:** HR as authoritative source and identity lifecycle automation; attribute changes drive flows. **Limitations:** Product-specific integration; not all tenants use same rules. **Rights:** Vendor rights; link only.

## I02 — Enable accidental deletions prevention

Microsoft Learn · Living documentation · [Entra provisioning](https://learn.microsoft.com/en-us/entra/identity/app-provisioning/accidental-deletions)

**Evidence:** official page. **Relevance:** Configured deletion threshold and administrative quarantine/review; direct precedent for safety gate. **Limitations:** Deletion counts, not adaptive multivariate changes. **Rights:** Vendor rights; link only.

## I03 — Application provisioning in quarantine status

Microsoft Learn · Living documentation · [Entra provisioning](https://learn.microsoft.com/entra/identity/app-provisioning/application-provisioning-quarantine-status)

**Evidence:** official page. **Relevance:** Operational quarantine behavior under provisioning errors. **Limitations:** Connector health quarantine is distinct from anomaly-scored data quarantine. **Rights:** Vendor rights; link only.

## I04 — Creating Identity Profiles

SailPoint · Living documentation · [Identity Security Cloud](https://documentation.sailpoint.com/saas/help/setup/identity_profiles.html)

**Evidence:** official page. **Relevance:** Authoritative sources, mapping and lifecycle configuration; defines cascade pathways. **Limitations:** Vendor-specific configuration; actual access impact requires target policy. **Rights:** Vendor rights; link only.

## I05 — Loading Account Data

SailPoint · Living documentation · [Identity Security Cloud](https://documentation.sailpoint.com/saas/help/accounts/loading_data.html)

**Evidence:** official page. **Relevance:** Aggregation modes and deletion-percentage safeguards. **Limitations:** Account deletion safety not general ML identity change detection. **Rights:** Vendor rights; link only.

## I06 — Import safeguards

Okta · Living documentation · [Okta import safeguards](https://help.okta.com/en-us/Content/Topics/users-groups-profiles/usgp-import-safeguard.htm)

**Evidence:** official page. **Relevance:** Configured import unassignment safeguards; first-import considerations. **Limitations:** Threshold-based, vendor-specific; not evidence for learned baselines. **Rights:** Vendor rights; link only.

## I07 — Resolve import safeguard warnings

Okta · Living documentation · [Okta import safeguards](https://help.okta.com/en-us/Content/topics/users-groups-profiles/usgp-resolve-import-safeguard.htm)

**Evidence:** official page. **Relevance:** Operator resume/cancel behavior; review workflow precedent. **Limitations:** Verify exact review scope and permission requirements in deployment. **Rights:** Vendor rights; link only.

## I08 — Workflows for Identity Threat Protection

Okta · Living documentation · [Okta ITP](https://help.okta.com/oie/en-us/Content/Topics/itp/workflows-for-itp.htm)

**Evidence:** official page. **Relevance:** Identity-risk signals can trigger remedial workflows. **Limitations:** Reactive ITDR differs from preventive source-data gate. **Rights:** Vendor rights; link only.
