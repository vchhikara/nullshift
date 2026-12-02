## 15. Licensing, security and interoperability considerations

### 15.1 Licensing and private use

| Component or ecosystem | Documented or candidate terms | Decision |
|---|---|---|
| Commercial IGA, Monte Carlo, Anomalo, Bigeye, Datadog, Splunk, cloud managed services | Proprietary/contractual; exact SKU pricing and rights unknown for this project | Research only; no purchase, subscription, paid trial or required external service |
| midPoint | 4.10+ EUPL core; version-specific dual licensing earlier; 4.11 custom connector validation policy [D18] [D19] | Private external adapter with stock connector only; review pinned version and connector licenses and security updates. Do not bypass or publish |
| Kafka, Flink, GX Core, OpenSearch | Apache-2.0 for cited OSS projects [O16] [O05] [O06] [A17] | Local use; retain notices and verify plugins/transitive terms |
| River, PyOD | BSD-family source licenses [O03] [O04] | Pin releases and keep notices; individual dependencies separately checked |
| Temporal server | MIT [O08]; SDKs/UI/other dependencies separately licensed | Self-host if needed; no Temporal Cloud subscription |
| PostgreSQL | PostgreSQL license [S10] | Local DB; verify extension licenses separately |
| Elastic, Camunda 8 | Edition-/component-specific licenses; paid self-managed capabilities/production restrictions [A20] [O11] | Avoid as mandatory private dependencies; no blanket license inference from source access |
| Soda Core | ELv2 from Jan 2026; source-available, internal use within restrictions, no circumvention/hosted-service use as prohibited [O02] [O15] | Optional for private use, not recommended as a strictly open-source dependency |
| Evidently, Elementary | Core repo licenses and commercial components distinct [O12] [O13] | Verify exact package/release and integration terms; optional |

Private internal use is not the same as unrestricted distribution. Software licenses, product contracts and hosted service terms are distinct. Check the exact artifacts, SPDX identifiers and license files at pinned commits, NOTICE obligations, model/data licenses, dependency tree and redistribution implications. Maintain an SBOM, package lock, security advisory review and update/rollback policy. Avoid installing proprietary plugins that silently require a cloud endpoint. This is a technical licensing screen, not legal advice. No actual license acquisition or network service activation occurred.

