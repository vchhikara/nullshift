# Source notes: Data Engineering

Original research notes based on observed abstracts, metadata, repository pages or official documentation, not a claim of full-text peer review. IDs resolve in the [source registry](../15-Source-Registry/SOURCE-REGISTRY.csv).

## E01 — Outbox Event Router

Debezium · Living documentation · [stable docs](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html)

**Evidence:** official page. **Relevance:** CDC outbox event routing, event IDs and aggregate keys. **Limitations:** Requires DB/CDC access; REST HR ingestion does not automatically provide CDC. **Rights:** Rights not verified; link only.

## E02 — Fault Tolerance

Apache Flink · Living documentation · [stable docs](https://nightlies.apache.org/flink/flink-docs-stable/docs/learn-flink/fault_tolerance/)

**Evidence:** official page. **Relevance:** Checkpoint/replay supports state consistency; end-to-end depends on sinks. **Limitations:** External REST side effects do not become exactly once automatically. **Rights:** Rights not verified; link only.

## E03 — Timely Stream Processing

Apache Flink · Living documentation · [stable docs](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/)

**Evidence:** official page. **Relevance:** Event time, processing time and watermarks; delayed data handling. **Limitations:** Batch closure and watermark policy must match source contract. **Rights:** Rights not verified; link only.

## E04 — Checkpointing

Apache Flink · Living documentation · [stable docs](https://nightlies.apache.org/flink/flink-docs-stable/docs/dev/datastream/fault-tolerance/checkpointing/)

**Evidence:** official page. **Relevance:** Checkpoint intervals, state recovery and backpressure considerations. **Limitations:** Infrastructure overhead; not required for daily small batches. **Rights:** Rights not verified; link only.

## E05 — Transactional outbox pattern

AWS Prescriptive Guidance · Living documentation · [Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)

**Evidence:** official page. **Relevance:** Addresses dual-write failure; idempotent consumer needed. **Limitations:** Not atomic across arbitrary downstream SaaS APIs. **Rights:** Vendor rights; link only.

## E06 — Event Sourcing pattern

Microsoft Azure Architecture Center · Living documentation · [Pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/event-sourcing)

**Evidence:** public excerpt. **Relevance:** Immutable history/replay and read models; recovery design option. **Limitations:** Public excerpt only; operational and privacy complexity. **Rights:** Vendor rights; link only.

## E07 — JSON Schema Draft 2020-12

JSON Schema project · 2022-06-16 publication · [2020-12](https://json-schema.org/draft/2020-12)

**Evidence:** official page. **Relevance:** Data contract for shape, presence, types and validation. **Limitations:** Structural checks cannot detect plausible but wrong mass updates. **Rights:** Spec terms not verified.

## E08 — OpenLineage object model

OpenLineage · Living documentation · [1.55.0 observed docs](https://openlineage.io/docs/spec/object-model/)

**Evidence:** official page. **Relevance:** Jobs, Runs and Datasets; provenance and lineage integration. **Limitations:** Lineage alone is not tamper-evident or an approval log. **Rights:** Rights not verified.

## E09 — CloudEvents

CNCF CloudEvents · Living specification · [Version not checked](https://cloudevents.io/)

**Evidence:** official page. **Relevance:** Portable event envelope with source and ID semantics. **Limitations:** Does not enforce idempotency, ordering, delivery or authorization. **Rights:** Rights not verified.

## E10 — Temporal Workflows

Temporal · Living documentation · [Version not checked](https://docs.temporal.io/workflows)

**Evidence:** official page. **Relevance:** Durable stateful workflow and recovery, candidate for approvals. **Limitations:** Workflow replay determinism and activity idempotency still required. **Rights:** Rights not verified.
