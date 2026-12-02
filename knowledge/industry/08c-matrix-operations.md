# NullShift | Source section 8.3

### 8.3 Operations and integration (requirements 18–24)

The 24 requested capability dimensions include separate authorized release and rejection columns to avoid conflating approval with discard.

| Candidate | Auditability | Replay | Horizontal scaling | Self-host | API integration | Customization | Open source |
|---|---|---|---|---|---|---|---|
| Omada [D01] [D02] [D37] | V | I | ? | V* | V | V* | X |
| Veza [D04] [D05] | C* | ? | ? | ? | ? | C* | X |
| SailPoint IIQ [D06] [D07] | V* | I | ? | V | V* | V | X |
| SailPoint ISC [D08] [D38] | V* | ? | ? | X | V | V | X |
| Entra [D09] [D10] [D11] | V* | I | ? | X | V | V* | X |
| Okta [D12] [D13] | V* | I | ? | X | V* | V* | X |
| midPoint [D14] [D15] [D16] [D17] | V | V* | I | V | V | V | V |
| Saviynt [D20] [D21] | V* | ? | ? | X | V | V* | X |
| One Identity [D22] [D41] | V* | I | ? | V | ? | V* | X |
| CyberArk [D23] [D24] | C* | ? | ? | ? | ? | C* | X |
| Ping IDM / PingOne [D26] [D31] [D32] | V* | I | ? | V* | V | V | X |
| IBM Verify [D33] [D34] | V* | ? | ? | V* | V* | V* | X |
| Oracle OIG [D35] | V* | V* | ? | V | V | V | X |
| SAP IPS [D25] | V* | I | ? | X | V* | V* | X |
| SecurEnds [D36] | C* | ? | ? | ? | ? | C* | X |
| Radiant Logic [D27] [D28] [D29] [D30] | V | ? | ? | V | V* | V* | X |
| Monte Carlo [A01] [A02] [A03] | V* | I | ? | ? | V | V* | X |
| Anomalo [A04] [A05] | C* | ? | ? | ? | ? | C* | X |
| Bigeye [A06] [A07] | V* | ? | ? | ? | V* | V* | X |
| GX Core [O01] [O16] | V* | I | I | V | V | V | V |
| Soda Core [O02] [O14] [O15] | V* | I | I | V | V | V | X* |
| Glue DQ [A09] | V* | I | ? | X | V | V* | X |
| BigQuery ML [A15] | V* | I | I | X | V | V | X |
| OpenSearch [A17] [A18] | V* | I | I | V | V | V | V |
| Elastic ML [A19] [A20] | V* | I | I | V | V | V* | X* |
| Splunk Toolkit [A21] [A22] | V* | I | I | V | V | V* | X |
| Datadog [A23] | V* | ? | ? | X | V* | V* | X |
| River / PyOD [O03] [O04] | I | I | I | V | V | V | V |
| Kafka / Flink [O05] [O06] [O07] | I | V | V | V | V | V | V |
| Temporal [O08] [O09] [O10] | V* | V* | I | V | V | V | V |
| Camunda 8 [O11] | V* | I | I | V | V | V | X* |
| Databricks expectations [A08] [A28] | V* | I | V* | X | V | V | X |
| CloudWatch [A10] | V* | I | ? | X | V | V* | X |
| Azure Monitor [A14] | V* | I | ? | X | V | V* | X |
| Google Cloud automatic DQ [A16] | V* | I | ? | X | V | V* | X |
| Evidently [O12] | I | I | I | V | V* | V | V* |
| Elementary [O13] | V* | I | I | V | V* | V | V* |
| NullShift proposed (not implemented) | I | I | I | I | I | I | I |

