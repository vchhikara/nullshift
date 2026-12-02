## 8. Capability comparison matrices

The next three matrices use the same candidate rows and 24 requirements. They evaluate native documented capabilities **in the described feature scope**, not every vendor extension. `V` = VERIFIED; `C` = VENDOR CLAIM; `I` = INFERRED/custom work; `?` = UNKNOWN; `X` = UNSUPPORTED for the component or documented feature; `*` = limited scope/analogous (does not pass the full requirement). The matrices are conservative: workflow approval is not equivalent to approval of a quarantined HR batch; retention is not equivalent to safe replay. Self-host means a self-managed deployment of the referenced component, not a commercial license grant. A platform-level `V*` for an approval or audit system does not certify batch-specific behavior.

### 8.1 Data and learning (requirements 1–9)

| Candidate | HR REST ingestion | Identity change tracking | Historical learning | Tenant baseline | Cohort baseline | Adaptive anomaly | Multivariate | Seasonal | Drift management |
|---|---|---|---|---|---|---|---|---|---|
| Omada [D01] [D02] [D37] | V* | V | ? | ? | ? | ? | ? | ? | ? |
| Veza [D04] [D05] | ? | C* | ? | ? | ? | ? | ? | ? | ? |
| SailPoint IIQ [D06] [D07] | ? | V | ? | ? | ? | ? | ? | ? | ? |
| SailPoint ISC [D08] [D38] | ? | V | ? | ? | ? | ? | ? | ? | ? |
| Entra [D09] [D10] [D11] | V | V* | ? | ? | ? | ? | ? | ? | ? |
| Okta [D12] [D13] | ? | V* | ? | ? | ? | ? | ? | ? | ? |
| midPoint [D14] [D15] [D16] [D17] | V* | V | ? | ? | ? | ? | ? | ? | ? |
| Saviynt [D20] [D21] | V | V* | ? | ? | ? | ? | ? | ? | ? |
| One Identity [D22] [D41] | ? | V* | ? | ? | ? | ? | ? | ? | ? |
| CyberArk [D23] [D24] | C* | C* | ? | ? | ? | ? | ? | ? | ? |
| Ping IDM / PingOne [D26] [D31] [D32] | V* | V | ? | ? | ? | ? | ? | ? | ? |
| IBM Verify [D33] [D34] | V* | V* | ? | ? | ? | ? | ? | ? | ? |
| Oracle OIG [D35] | V* | V | ? | ? | ? | ? | ? | ? | ? |
| SAP IPS [D25] | V* | V* | ? | ? | ? | ? | ? | ? | ? |
| SecurEnds [D36] | C* | C* | ? | ? | ? | ? | ? | ? | ? |
| Radiant Logic [D27] [D28] [D29] [D30] | V* | V | ? | ? | ? | ? | ? | ? | ? |
| Monte Carlo [A01] [A02] [A03] | I | I | V | I | V* | V | ? | V* | V* |
| Anomalo [A04] [A05] | I | I | C | I | C* | C | C | C* | ? |
| Bigeye [A06] [A07] | I | I | V | I | I | V | ? | V | ? |
| GX Core [O01] [O16] | I | I | I | I | I | X | I | I | I |
| Soda Core [O02] [O14] [O15] | I | I | I | I | I | X | I | I | I |
| Glue DQ [A09] | I | I | V | I | I | V | ? | V* | V* |
| BigQuery ML [A15] | I | I | V | I | I | V* | V | V* | I |
| OpenSearch [A17] [A18] | I | I | V | I | I | V | V* | I | I |
| Elastic ML [A19] [A20] | I | I | V | I | V* | V | ? | V* | I |
| Splunk Toolkit [A21] [A22] | I | I | V | I | V | V | V | I | V* |
| Datadog [A23] | I | I | V | I | I | V | ? | V | I |
| River / PyOD [O03] [O04] | X | I | V | I | I | V | V | I | V* |
| Kafka / Flink [O05] [O06] [O07] | I | I | I | I | I | I | I | I | I |
| Temporal [O08] [O09] [O10] | I | I | X | X | X | X | X | X | X |
| Camunda 8 [O11] | I | I | X | X | X | X | X | X | X |
| Databricks expectations [A08] [A28] | I | I | I | I | I | X | I | I | I |
| CloudWatch [A10] | I | I | V | I | I | V | ? | V* | I |
| Azure Monitor [A14] | I | I | V | I | I | V | ? | V | I |
| Google Cloud automatic DQ [A16] | I | I | I | I | I | ? | I | I | I |
| Evidently [O12] | I | I | V* | I | I | V* | V* | I | V* |
| Elementary [O13] | I | I | V* | I | I | V* | ? | I | I |
| NullShift proposed (not implemented) | I | I | I | I | I | I | I | I | I |

