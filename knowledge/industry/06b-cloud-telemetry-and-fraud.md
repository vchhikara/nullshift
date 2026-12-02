# NullShift | Source section 6.2–6.4

### 6.2 Cloud anomaly detection and time series

| Service | Mechanism / evidence | Use and limitations | Lifecycle |
|---|---|---|---|
| AWS Glue Data Quality anomaly detection | Learns historical DQ statistics; trend/seasonal behavior; anomaly exclusions | Learn change counts and ratios; anomalous observations do not automatically change DQ score; exclusion/learning admission is essential | Documented service; paid usage; no use planned. [A09] |
| Amazon CloudWatch anomaly detection | Expected metric bands; periodic patterns; configurable exclusions | Monitor change volumes or worker performance; alerting is not a barrier | Documented current capability; paid service. [A10] |
| AWS Lookout for Metrics | Historical managed anomaly service | Not a current candidate | Ended 10 Oct 2025. [A11] |
| Azure Anomaly Detector | Historical managed service | Not a current candidate | Retired Oct 2026; the roadmap specifies October 1 and the lifecycle listing October 2 (PT); the reason for the discrepancy is not established. Both are past. [A12] [A13] |
| Azure Monitor dynamic thresholds | Learned dynamic thresholds over time series | Univariate metric alerting; minimum history and gradual change limitations | Documented, commercial Azure monitoring. [A14] |
| BigQuery ML / Google Cloud | ARIMA_PLUS/XREG, k-means, PCA, autoencoder and relevant detection functions | Candidate models for staged aggregate/feature tables; SQL outputs must be integrated into gate | Documented managed service; not a free-deployment assumption. [A15] |
| Google Knowledge Catalog data quality | Rules/scans and results | Data contract and quality evidence; must arrange scans and gate explicitly | Documented current naming in retrieved guide. [A16] |
| OpenSearch / Amazon OpenSearch Service | Random Cut Forest (RCF), anomaly grade/confidence on aggregate features | Local or hosted telemetry detector; useful for time series and monitoring; score not risk probability | OSS and managed variants; avoid assuming managed cost is zero. [A17] [A18] |

### 6.3 Telemetry, security analytics and fraud transfer

**Elastic ML:** population jobs compare entities to peers; influencer fields help explain unusual metric behavior. Multiple metric jobs do not necessarily learn a true joint distribution. Use cohort features as a conceptual pattern; no evidence that Elastic automatically seals and releases an HR batch. Advanced ML availability is edition/license-dependent. [A19] [A20]

**Splunk AI/ML Toolkit:** the 5.6.x technical documentation includes fitted density models, grouped fits and incremental updates; multivariate outlier functionality is also documented. The toolkit can score normalized change records or aggregates, but an alert/action is not inherently a pre-provisioning guard. Commercial Splunk Enterprise/Cloud deployment and add-on terms apply. [A21] [A22]

**Datadog:** basic, agile and robust anomaly-monitor methods are useful seasonal baselines for daily change rates; the documented methods differ in responsiveness to a shift. Its primary control is a monitoring alert, not prevention of HR-induced provisioning. [A23]

**Fraud detection and UEBA:** transferable concepts are entity/cohort baselines, velocity rules, confidence-aware risk triage, delayed labels, cost-sensitive thresholds, case queues, analyst feedback and controlled overrides. Elastic's documented ML rule examples illustrate unusual login times, transfer volumes and rare process activity [A24]. Stripe Radar combines ML risk with configurable allow/block/review rules, but normal review can still allow a payment to be processed, demonstrating why a review queue is not itself a preventive hold. [A26] Amazon Fraud Detector stopped accepting new customers on 7 November 2025; it is not a viable new-service choice, which is distinct from claiming it shut down for all existing customers. [A25] These are evidence for analogous analytics, not for a dedicated payment-fraud or UEBA product solving authoritative data integrity. A payment transaction is generally evaluated against an action decision; a batch of HR updates is correlated and can have extensive asynchronous side effects. Avoid importing per-user suspicion semantics or inferring intent. A risk score should refer to the data change/operational exposure, not an employee's trustworthiness.

**Streaming and orchestration:** Kafka supplies durable event retention and replay; Flink supplies keyed state and windowed computations with checkpoint recovery; Temporal supplies durable workflow state and messages. None supplies the business decision or identity semantics. Camunda models approval workflows well, but current self-managed production license terms restrict free private use. [O05] [O06] [O07] [O08] [O09] [O10] [O11]

### 6.4 Unresolved adjacent search boundaries

Dedicated fraud platforms, niche identity-data quality vendors and data contract products may have proprietary pre-action enforcement not found in the reviewed public sources. The comparative analysis of fraud is capability-transfer focused, not a complete commercial fraud-platform procurement survey. A separate vendor RFI could broaden it, but no paid research or outreach was undertaken.

