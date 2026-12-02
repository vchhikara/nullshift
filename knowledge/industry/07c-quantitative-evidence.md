# NullShift | Source section 7.3

### 7.3 Public quantitative evidence versus missing evidence

The following are *documented operating constraints*, not measured industry detection performance:

- Entra inbound provisioning request limits in section 7.1 [D10]; acceptance of a request does not prove completion or latency.
- Monte Carlo documentation describes initial training windows and subsequent historical model updates; segmented metric limits are product-specific, not a validated identity throughput number. [A01] [A02]
- Anomalo describes sampling and training history; its examples do not establish recall on rare privileged employees. [A04] [A05]
- Azure Monitor describes minimum observations and elapsed history before dynamic thresholding; seasonal coverage takes longer. [A14]
- Splunk documentation recommends sufficient samples per fitted distribution (at least 50 in the cited DensityFunction guidance); grouped sparse samples remain a statistical concern. [A21]
- Kafka/Flink and Temporal documentation establishes semantics, not the performance of this proposed composition. [O05] [O07] [O09]

Commercial price evidence was deliberately limited to the evaluated feature rather than generic list prices, because tenant size, connector entitlements, edition and hosting are unprovided. Published licensing evidence establishes that ELv2 Soda Core permits qualified private internal use [O02], Temporal server is MIT [O08], and Camunda production deployment of compiled core components requires a paid edition [O11]. These are not zero total-cost claims: local hardware, storage, security maintenance and engineering effort still matter. Exact comparable commercial quotes were not obtained under the no-purchase rule.

No comparable public benchmark was established across serious direct IGA candidates for the same sealed batch, identical HR change distribution, authorized release and downstream effect trace. Commercial feature-specific pricing and SLAs also remain unverified. Avoid extrapolating marketing-scale figures to a safety-critical workload.

