# NullShift | Source section 18.1

### 18.1 Identity governance and industry primary sources

| ID | Publisher / author | Document and canonical URL | Publication / version | Evidence scope / limitation |
|---|---|---|---|---|
| D01 | Omada | [Import and onboarding thresholds][D01] | 14.0.16; n.d. | Versioned technical documentation; staged import suspension, scope and resume/reject semantics. Not ML or a live integration test. |
| D02 | Omada | [Operational thresholds][D02] | 16.0.1; n.d. | Current versioned design documentation; distinguish import and provisioning safeguards. |
| D03 | Omada | [Horizon system onboarding][D03] | Horizon; n.d. | Streaming onboarding and cumulative limits; not equivalent to atomic staged import. |
| D04 | Veza | [February 2026 product updates][D04] | Feb 2026 | Vendor release announcement; Predictive Safety Limits and identity property change trigger; full API, learning and hold semantics unknown. |
| D05 | ServiceNow / SEC | [Quarterly report, business combinations][D05] | Quarter ended 2026-03-31 | Public filing corroborates acquisition; not a technical feature test. |
| D06 | SailPoint | [Identity Processing Threshold][D06] | IdentityIQ 8.3; n.d. | Explicit Rapid Setup threshold behavior; do not generalize to all identity writes or SaaS. |
| D07 | SailPoint | [Identity Refresh task][D07] | IdentityIQ 8.5; n.d. | Refresh/lifecycle options; version-specific operational control. |
| D08 | SailPoint | [Identity Profiles][D08] | Cloud documentation; n.d. | Authoritative source and identity attributes; not evidence of historical anomaly quarantine. |
| D09 | Microsoft | [Prevent accidental deletions][D09] | Entra; living docs | Technical documentation; deletion-specific threshold and review, not general changes. |
| D10 | Microsoft | [API-driven inbound provisioning concepts][D10] | Entra; living docs | API and request limits; service limits not measured throughput. |
| D11 | Microsoft | [Plan cloud HR provisioning][D11] | Entra; living docs | HR source connectors and provisioning design. |
| D12 | Okta | [Import safeguards][D12] | Identity Engine; n.d. | Unassignment scope and exclusions; not adaptive attribute anomaly detection. |
| D13 | Okta | [Early-access release notes][D13] | Living release notes | Paused import handling and feature availability; edition/GA status needs confirmation. |
| D14 | Evolveum | [Simulation][D14] | midPoint 4.11 docs; updated 2026-09-11 | Preview/dry-run behavior; not learned anomaly detection or proof of isolation of every external effect. |
| D15 | Evolveum | [Activity thresholds][D15] | Master docs; n.d. | Task stop semantics; previous changes may already be committed; verify against selected release. |
| D16 | Evolveum | [Synchronization][D16] | Master docs; n.d. | Resource synchronization and mapping architecture; connector-specific behavior. |
| D17 | Evolveum | [midPoint 4.11.1 release][D17] | 2026-11-27 | Release evidence; not independent security or compatibility validation. |
| D18 | Evolveum | [Validate connector][D18] | 4.11 policy; n.d. | Explicit custom connector validation, catalog and subscription constraints. |
| D19 | Evolveum | [Frequently asked questions][D19] | Living FAQ; n.d. | Core licensing and subscription distinctions; see also Evolveum EUPL announcement. |
| D20 | Saviynt / HashiCorp registry | [REST connection resource][D20] | Provider latest; n.d. | Provider schema demonstrates configuration fields, not actual runtime behavior. |
| D21 | Saviynt / HashiCorp registry | [User import job resource][D21] | Provider latest; n.d. | Threshold configuration evidence only; exact stopping/release behavior unknown. |
| D22 | One Identity | [Process monitoring and troubleshooting guide][D22] | Identity Manager 9.3; n.d. | Operational process monitoring and recovery; not atomic pre-import quarantine. |
| D23 | CyberArk | [CyberArk Provisioning][D23] | 2026-02-13 | Vendor solution description; JML, HR and profile-based access, not a batch-anomaly model. |
| D24 | CyberArk / SEC | [2024 annual filing and Zilla acquisition][D24] | 2025 filing; acquisition 2025-02-12 | Public filing; product lineage and capabilities, not technical verification. |
| D25 | SAP | [Entity deletion issues][D25] | Identity Provisioning; living docs | Deletion safety and configuration troubleshooting; limited operation scope. |
| D26 | Ping Identity | [Create a Workday connection][D26] | PingOne; n.d. | Specific HR integration; no general upstream anomaly guarantee. |
| D27 | Radiant Logic | [Identity Observability introduction][D27] | IDO v2; n.d. | Identity data analysis architecture; not a transactional IGA admission guarantee. |
| D28 | Radiant Logic | [Data sync starter guide][D28] | IDO v2; n.d. | Data pipeline/identity mapping; verify history retention and exact source configuration. |
| D29 | Radiant Logic | [Creating controls][D29] | IDO v2; n.d. | Identity data controls and checks; no proof of safe automatic batch hold. |
| D30 | Radiant Logic | [Remediation overview][D30] | IDO v2; n.d. | Remediation workflow and scope; distinguish correction from prevention. |
| D31 | Ping Identity | [Managed objects][D31] | PingIDM 7.5; n.d. | Identity data representation; custom attributes and object behavior. |
| D32 | Ping Identity | [Provisioning][D32] | PingOne; n.d. | Provisioning errors and circuit-breaker behavior; operational failures are not source-data anomalies. |
| D33 | IBM | [Managing identity feed][D33] | Security Verify; living docs | Identity feed and HR connector evidence; edition-specific. |
| D34 | IBM | [Identity feed management][D34] | Security Verify Governance and Intelligence 11.0.0; n.d. | Feed configuration/workflows; not proof of adaptive upstream holds. |
| D35 | Oracle | [Managing reconciliation][D35] | Identity Governance 14.1.2; n.d. | Trusted reconciliation, event status and recovery; not a pre-commit batch gate. |
| D36 | SecurEnds | [Identity Governance and Administration][D36] | Vendor product page; n.d. | Vendor description of HR/IGA features; technical scope, algorithms and performance unknown. |
| D37 | Omada | [REST collector][D37] | Connector docs; n.d. | REST collection evidence; test compatibility with staged import in exact version. |
| D38 | SailPoint | [Build a workflow][D38] | Cloud documentation; n.d. | Event-triggered workflow construction; not proof of pre-mutation intercept. |
| D39 | Microsoft | [How provisioning works][D39] | Entra; living docs | Cycles, errors and quarantine; distinguish failure-triggered quarantine from source admission. |
| D40 | Evolveum | [Release history][D40] | Living record; Nov 2026 release entries | Release and version evidence; deployment requires chosen supported pin. |
| D41 | One Identity | [Configuration guide][D41] | Identity Manager 9.3; n.d. | Configurable emergency stop; actual task side effects and scope require testing. |
| D43 | Palo Alto Networks / SEC | [Annual report business combinations][D43] | Year ended 2026-07-31 | Public filing; CyberArk acquisition completed 2026-02-11; product roadmap and terms may change. |
| D44 | Evolveum | [midPoint adopting EUPL][D44] | 2025-09; announcement | First-party announcement of core license transition; connector runtime policy separately documented. |
| D45 | Evolveum | [midPoint 4.8.14 release][D45] | 2026-09-08 | Alternative LTS line release evidence; verify security/support dates at adoption. |

[D01]: https://documentation.omadaidentity.com/docs/14.0.16/process-flow/import-onboarding/task-and-settings/import-onboarding-tasks-and-settings-threshold/
[D02]: https://documentation.omadaidentity.com/docs/16.0.1/theoretical-overview/operations/thresholds/
[D03]: https://documentation.omadaidentity.com/docs/horizon/horizon-system-onboarding/
[D04]: https://veza.com/blog/veza-product-updates-february-2026/
[D05]: https://www.sec.gov/Archives/edgar/data/1373715/000137371526000056/now-20260331.htm
[D06]: https://documentation.sailpoint.com/identityiq_83/help/rapidsetup/identityprocessingthreshold.htm
[D07]: https://documentation.sailpoint.com/identityiq/8.5/help/tasks/task_types/identity_refresh.html
[D08]: https://documentation.sailpoint.com/saas/help/setup/identity_profiles.html
[D09]: https://learn.microsoft.com/en-us/entra/identity/app-provisioning/accidental-deletions
[D10]: https://learn.microsoft.com/azure/active-directory/app-provisioning/inbound-provisioning-api-concepts
[D11]: https://learn.microsoft.com/en-us/entra/identity/app-provisioning/plan-cloud-hr-provision
[D12]: https://help.okta.com/oie/en-us/Content/topics/users-groups-profiles/usgp-import-safeguard.htm
[D13]: https://help.okta.com/oie/en-us/Content/Topics/ReleaseNotes/early-access.htm
[D14]: https://docs.evolveum.com/midpoint/reference/support-4.11/simulation/
[D15]: https://docs.evolveum.com/midpoint/reference/master/tasks/thresholds/
[D16]: https://docs.evolveum.com/midpoint/reference/master/resources/resource-configuration/schema-handling/synchronization/
[D17]: https://docs.evolveum.com/midpoint/release/4.11.1/
[D18]: https://docs.evolveum.com/connectors/integration-catalog/share-connectors/validate-connector/
[D19]: https://evolveum.com/faq/
[D20]: https://registry.terraform.io/providers/saviynt/saviynt/latest/docs/resources/rest_connection_resource
[D21]: https://registry.terraform.io/providers/saviynt/saviynt/latest/docs/resources/user_import_job_resource
[D22]: https://support.oneidentity.com/technical-documents/identity-manager/9.3/process-monitoring-and-troubleshooting-guide/6
[D23]: https://www.cyberark.com/resources/identity-governance-administration/cyberark-provisioning
[D24]: https://www.sec.gov/Archives/edgar/data/1598110/000117891325000811/zk2532806.htm
[D25]: https://help.sap.com/docs/identity-provisioning/identity-provisioning/entity-deletion-issues
[D26]: https://docs.pingidentity.com/pingone/integrations/p1_create_workday_connection.html
[D27]: https://developer.radiantlogic.com/ido/v2/introduction/overview/
[D28]: https://developer.radiantlogic.com/ido/v2/data-sync/starter-guide/
[D29]: https://developer.radiantlogic.com/ido/v2/controls/creating-controls/
[D30]: https://developer.radiantlogic.com/ido/v2/remediation/overview/
[D31]: https://docs.pingidentity.com/pingidm/7.5/objects-guide/appendix-managed-objects.html
[D32]: https://docs.pingidentity.com/pingone/integrations/p1_provisioning.html
[D33]: https://www.ibm.com/docs/en/security-verify?topic=directories-managing-identity-feed
[D34]: https://www.ibm.com/docs/en/sig-and-i/11.0.0?topic=configuring-identity-feed-management
[D35]: https://docs.oracle.com/en/middleware/idm/identity-governance/14.1.2/omadm/managing-reconciliation.html
[D36]: https://www.securends.com/identity-governance-administration-iga/
[D37]: https://documentation.omadaidentity.com/connectivity/rest/rest-collector/
[D38]: https://documentation.sailpoint.com/saas/help/workflows/workflow-build.html
[D39]: https://learn.microsoft.com/en-us/entra/identity/app-provisioning/how-provisioning-works
[D40]: https://docs.evolveum.com/midpoint/history/
[D41]: https://support.oneidentity.com/technical-documents/identity-manager/9.3/configuration-guide/26
[D43]: https://www.sec.gov/Archives/edgar/data/1327567/000132756726000023/panw-20260731.htm
[D44]: https://evolveum.com/midpoint-adopting-eupl/
[D45]: https://docs.evolveum.com/midpoint/release/4.8.14/
