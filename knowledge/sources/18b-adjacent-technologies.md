# NullShift | Source section 18.2

### 18.2 Adjacent technologies and transferable industry mechanisms

| ID | Publisher / author | Document and canonical URL | Publication / version | Evidence scope / limitation |
|---|---|---|---|---|
| A01 | Monte Carlo | [Metric monitors][A01] | Living docs; n.d. | Documented custom and segmented metric monitoring; limits not end-to-end capacity evidence. |
| A02 | Monte Carlo | [Anomaly detection overview][A02] | Living docs; n.d. | Historical model behavior; tuning/recurrence details in related docs; no identity semantics. |
| A03 | Monte Carlo | [Circuit breakers][A03] | Living docs; n.d. | Supported monitor types, orchestration/API behavior and fail-open defaults; not a complete adaptive batch gate. |
| A04 | Anomalo | [How to build an ML model for data quality monitoring][A04] | 2025-04-01 | Vendor technical explanation; not source code or independent performance test. |
| A05 | Anomalo | [Data observability tools][A05] | Vendor product page; n.d. | Vendor claims about monitoring, samples and history requirements; independent accuracy unavailable. |
| A06 | Bigeye | [Autothresholds][A06] | Living docs; n.d. | Adaptive metric ranges and feedback behavior; no atomic hold. |
| A07 | Bigeye | [Available metrics][A07] | Living docs; n.d. | Detailed volume, completeness, distributions and other metrics, not identity transition models. |
| A08 | Databricks | [Pipeline expectations][A08] | Lakeflow Declarative Pipelines; living docs | Constraint actions and failure semantics; pipeline architecture determines external gate. |
| A09 | AWS | [Glue Data Quality anomaly detection][A09] | Living docs; n.d. | History, anomaly handling and feedback; service charges and learning contamination risk. |
| A10 | AWS | [CloudWatch anomaly detection][A10] | Living docs; n.d. | Metric baseline and bands; infrastructure metric monitoring, no IGA gate. |
| A11 | AWS | [Transitioning off Amazon Lookout for Metrics][A11] | 2024-10-09; support end 2025-10-10 | Official lifecycle notice; historical service not viable for new architecture. |
| A12 | Microsoft Azure | [Anomaly Detector retirement announcement][A12] | 2023-09-29; announced 2026-10-01 | Official roadmap notice; see lifecycle record for slightly different date. |
| A13 | Microsoft | [Azure Anomaly Detector lifecycle][A13] | Retirement 2026-10-02 PT | Official lifecycle record; both retirement dates precede retrieval. |
| A14 | Microsoft | [Dynamic thresholds][A14] | Azure Monitor; living docs | History/sample and seasonality requirements; monitoring not source isolation. |
| A15 | Google Cloud | [ML.DETECT_ANOMALIES][A15] | BigQuery ML; living docs | Documented model-specific anomaly outputs; no free local service or business approval. |
| A16 | Google Cloud | [Automatic data quality overview][A16] | Knowledge Catalog; living docs | Managed data quality scans and rules; no evidence of upstream IGA gate. |
| A17 | OpenSearch project | [Anomaly detection source][A17] | Repository; living source | Open-source implementation and license; inspect exact release dependencies. |
| A18 | OpenSearch | [Anomaly detection documentation][A18] | Latest docs; n.d. | Random Cut Forest, score and confidence; not probability of corrupt HR batch. |
| A19 | Elastic | [Configuring population analysis][A19] | Current Elastic docs; n.d. | Population/peer analysis; not an atomic business admission decision. |
| A20 | Elastic | [Subscription feature matrix][A20] | Living matrix; n.d. | Edition entitlements; anomaly detection alerts are paid tiers; verify current chosen feature. |
| A21 | Splunk | [Algorithms and scoring metrics][A21] | AI Toolkit 5.6.0; updated 2026-03-12 | Algorithm inventory and inputs; vendor docs not a production benchmark. |
| A22 | Splunk | [Algorithm support of key ML SPL commands][A22] | AI Toolkit 5.6.4; 2025-12-03 | Incremental fit and grouping support vary by algorithm; no generic business gate. |
| A23 | Datadog | [Anomaly monitor][A23] | Living docs; n.d. | Adaptive metric monitoring and seasonality; no source-batch hold. |
| A24 | Elastic | [Machine learning rules][A24] | Living docs; n.d. | Analogous security behavior examples, adaptive alerting and required entitlement; not HR integrity. |
| A25 | AWS | [Amazon Fraud Detector availability change][A25] | 2025-11-07 new-customer restriction | Official availability notice; distinguish no new customers from full retirement. |
| A26 | Stripe | [Radar rules guide][A26] | Living guide; n.d. | Vendor-documented ML risk plus rule hierarchy, allow/block/review. Ordinary review does not prevent payment capture; strong analogy for why review is not quarantine. |
| A27 | Monte Carlo | [Tuning thresholds][A27] | Living docs; n.d. | Vendor-documented recurring anomaly adaptation; learning policy must be isolated from corrupted inputs. |
| A28 | Databricks | [Lakeflow pipeline best practices][A28] | Living docs; n.d. | Data quality/quarantine pattern; row quarantine is not whole-batch approval or IGA release. |

[A01]: https://docs.getmontecarlo.com/docs/metric-monitors
[A02]: https://docs.getmontecarlo.com/docs/anomaly-detection-overview
[A03]: https://docs.getmontecarlo.com/docs/circuit-breakers
[A04]: https://www.anomalo.com/blog/chapter-4-how-to-build-a-machine-learning-model-for-data-quality-monitoring/
[A05]: https://www.anomalo.com/data-observability-tools/
[A06]: https://docs.bigeye.com/docs/autothresholds
[A07]: https://docs.bigeye.com/docs/available-metrics
[A08]: https://docs.databricks.com/aws/en/ldp/expectations
[A09]: https://docs.aws.amazon.com/glue/latest/dg/data-quality-anomaly-detection.html
[A10]: https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Anomaly_Detection.html
[A11]: https://aws.amazon.com/blogs/machine-learning/transitioning-off-amazon-lookout-for-metrics/
[A12]: https://azure.microsoft.com/en-gb/updates?id=ai-services-anomaly-detector-will-be-retired-on-1-october-2026
[A13]: https://learn.microsoft.com/en-us/lifecycle/products/azure-anomaly-detector
[A14]: https://learn.microsoft.com/en-us/azure/azure-monitor/alerts/alerts-dynamic-thresholds
[A15]: https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-detect-anomalies
[A16]: https://docs.cloud.google.com/knowledge-catalog/docs/auto-data-quality-overview
[A17]: https://github.com/opensearch-project/anomaly-detection
[A18]: https://docs.opensearch.org/latest/observing-your-data/ad/index/
[A19]: https://www.elastic.co/docs/explore-analyze/machine-learning/anomaly-detection/ml-configuring-populations
[A20]: https://www.elastic.co/subscriptions
[A21]: https://help.splunk.com/en/splunk-cloud-platform/apply-machine-learning/use-ai-toolkit/5.6.0/algorithms-and-scoring-metrics-in-mltk/algorithms-in-the-splunk-machine-learning-toolkit
[A22]: https://help.splunk.com/en/splunk-enterprise/apply-machine-learning/use-ai-toolkit/5.6.4/algorithms-and-scoring-metrics-in-the-ai-toolkit/algorithm-support-of-key-ml-spl-commands-quick-reference
[A23]: https://docs.datadoghq.com/monitors/types/anomaly/
[A24]: https://www.elastic.co/docs/solutions/security/detect-and-alert/machine-learning
[A25]: https://docs.aws.amazon.com/frauddetector/latest/ug/frauddetector-availability-change.html
[A26]: https://stripe.com/guides/radar-rules-101
[A27]: https://docs.getmontecarlo.com/docs/tuning-thresholds
[A28]: https://docs.databricks.com/aws/en/ldp/best-practices
