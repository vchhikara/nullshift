## STO - storage, transactional and analytical architecture

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| STO-01 | PostgreSQL control authority; immutable raw and canonical artifacts; Arrow/Parquet history; Polars feature compute and read-only DuckDB analytics; explicit data ownership | Architecture ADR, schema, query examples and complete trace from sealed payload to authorized release; no analytical engine controls release |
| STO-02 | Cross-store finalize-before-reference, durable artifact writes, checksum/manifest and permission validation, conservative orphan inventory, consistent backup/restore | Inject crash before and after artifact finalize/DB commit; missing/damaged artifacts, disk-full and restore mismatch tests; no incomplete artifact release |
| STO-03 | Versioned migrations, scoped relational constraints, short transactions, bounded pool, lock order, retry serialization/deadlocks, bulk/set-based ingestion | Actual PostgreSQL migrations and upgrade tests, query plans, concurrent commits and retries; no SQLite substitute |
| STO-04 | Current identity projection plus ordered deltas/checkpoints where appropriate; raw evidence retention separated from ML history, reconstructability, partition/compaction strategy, efficient indexed queries | Rebuild exact prior state, verify checkpoint/change chain; compare full/sparse storage cost, historical scan and ingestion simultaneously |
| STO-05 | Tenant keys/FKs and RLS with non-owner/non-BYPASSRLS runtime identities, safe pool context/reset and least-privilege storage permissions | Direct SQL and authenticated API cross-tenant tests, missing context fail closed, reused pooled connection, wrong tenant artifact and FK denial |
| STO-06 | Storage maintenance and resource bounds (WAL/bloat/autovacuum, pool, capacity, I/O, lock waits) | Actual metrics under load; backup/restore test verifies referenced artifacts, model and policy consistency |

