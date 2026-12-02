# NullShift | Source section 18.3

### 18.3 Open-source and source-available projects

| ID | Publisher / author | Document and canonical URL | Publication / version | Evidence scope / limitation |
|---|---|---|---|---|
| O01 | Great Expectations | [Checkpoint API][O01] | GX Core 1.25.0; n.d. | Validation definitions and actions; action is not automatically a hard IGA gate. |
| O02 | Soda | [Soda Core license update][O02] | 2026-01-27 | First-party license transition Apache-2.0 to ELv2; internal use allowed subject to terms, not OSI open source in current line. |
| O03 | River / PyPI | [River package and metadata][O03] | 0.27.0; 2026-11-13 | Verified release metadata, BSD-3-Clause, online algorithms and feature inventory. |
| O04 | PyOD / PyPI | [PyOD package][O04] | Nov 2026 release record; living metadata | Package release, license and algorithm inventory; no workload benchmark. |
| O05 | Apache Kafka | [Downloads][O05] | 4.4.0; 2026-10-22 | Release evidence; semantics require documentation for pinned release. |
| O06 | Apache Flink | [Community update Q2 2026][O06] | 2026-07-30; 2.3.0 released 2026-06-25 | Release and project activity; not proof of newest patch or connector compatibility. |
| O07 | Apache Flink | [Kafka connector][O07] | Stable docs; living version | Checkpoint-dependent sink guarantees, consumer settings; external IGA exactly-once not covered. |
| O08 | Temporal | [Temporal server source][O08] | Living repository | Server architecture and MIT license; dependency and SDK licenses separate. |
| O09 | Temporal | [Self-hosted Temporal][O09] | Living docs; n.d. | Supported deployment and operational concerns; not a tested NullShift deployment. |
| O10 | Temporal | [Workflow message passing][O10] | Living docs; n.d. | Queries, signals, updates; business authorization and immutable approvals are custom. |
| O11 | Camunda | [Camunda 8 licensing][O11] | 8.6 onward; living docs | Component-specific source, distribution and production-use terms; check exact release and permitted use. |
| O12 | Evidently | [Evidently source repository][O12] | Living repository | Statistical drift tools; exact package license/release and dependencies must be pinned. |
| O13 | Elementary | [Elementary source repository][O13] | Living repository | dbt-oriented observability; community vs commercial separation. |
| O14 | Soda | [Soda Core repository][O14] | v4; living source | YAML data contracts, CLI/Python API and connectors; separate Cloud monitoring. Repository license and release terms must be read together with O02. |
| O15 | Soda | [Soda Core LICENSE][O15] | Current main branch; n.d. | ELv2 actual license text; internal use permitted within restrictions, not OSI open source. |
| O16 | Great Expectations | [GX Core source repository][O16] | Living source | Apache-2.0 core source; separate commercial offering and dependencies. |

[O01]: https://docs.greatexpectations.io/docs/reference/api/checkpoint_class/
[O02]: https://soda.io/blog/soda-core-license-update-moving-to-elastic-license
[O03]: https://pypi.org/project/river/0.27.0/
[O04]: https://pypi.org/project/pyod/
[O05]: https://kafka.apache.org/community/downloads/
[O06]: https://flink.apache.org/2026/07/30/flink-community-update-for-q2-2026/
[O07]: https://nightlies.apache.org/flink/flink-docs-stable/docs/connectors/datastream/kafka/
[O08]: https://github.com/temporalio/temporal
[O09]: https://docs.temporal.io/self-hosted-guide
[O10]: https://docs.temporal.io/encyclopedia/workflow-message-passing
[O11]: https://docs.camunda.io/docs/reference/licenses/
[O12]: https://github.com/evidentlyai/evidently
[O13]: https://github.com/elementary-data/elementary
[O14]: https://github.com/sodadata/soda-core
[O15]: https://github.com/sodadata/soda-core/blob/main/LICENSE
[O16]: https://github.com/great-expectations/great_expectations
