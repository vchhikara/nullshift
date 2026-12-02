## 14. Industry benchmarking and proposed acceptance criteria

### 14.1 Evidence-backed reference behaviors, not fabricated industry measurements

| Dimension | Documented benchmark precedent | Limit of evidence |
|---|---|---|
| Prevention | Omada staged import and owner decision [D01] [D02]; Veza prospective workflow stop [D04]; IIQ aborts applicable refresh [D06] | Versions/scope differ; no comparable end-to-end controlled test |
| Adaptive modeling | Data observability dynamic metric/distribution monitoring [A01] [A04] [A06]; seasonal monitors [A14] [A23] | No common HR incident corpus or published matched ROC/PR results |
| Explanation | Omada actual threshold percentages [D01]; Anomalo examples/segments [A04] [A05]; Elastic influencers [A19] | Not calibrated business-impact explanations |
| Recovery | Oracle event retry [D35]; Kafka logs and Flink checkpoints [O05] [O07]; Temporal workflow history [O09] | External effect correctness remains target-specific |
| Throughput/latency | Entra explicit request quotas [D10], Oracle batch sizing [D35] | Quotas/configuration not observed sustained throughput; no validated cross-vendor p95 |
| Security/audit | Scoped admin release in Omada/Entra; identity remediation RBAC [D09] [D30] | Not independent assurance of this proposed gateway |

The following targets are **proposed private engineering acceptance criteria**, not published industry performance. They require implementation and testing. Do not report them as achieved. Select thresholds before viewing held-out results and publish actual hardware, dataset, configuration, and confidence intervals.

