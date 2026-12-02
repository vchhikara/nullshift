# ADR-0003: Separate control, artifact and analytical planes

Requirements: STO-01, STO-02, STO-04, STO-06, ING-02, ING-04, PERF-02

## Context

Raw evidence must stay exact. History scans must not compete with approval transactions. DB and file store fail independently.

## Decision

Artifacts: write-once files behind a replaceable interface. Order: stage, fsync the file, atomic rename, fsync the parent directory, digest check, then DB commit. At use, read the bytes once, verify the digest on those bytes and use exactly those bytes (no hash-then-reopen). Parquet/Arrow hold derived history. Polars and NumPy compute. DuckDB reads read-only. Immutable Parquet partitions plus a DB manifest control visibility. A backup manifest pairs the DB backup with an artifact inventory digest. No analytical store has release authority.

## Rejected alternatives

- SQL-only: one failure domain. History scans and large payloads load the control database.
- Object store now: no need on one host. Keep the interface so it can change later.
- ClickHouse or a feature store: deferred until a measured bottleneck.

## Conditions that would change this decision

A measured scan or storage bottleneck that role isolation and resource limits do not fix. Then write a new ADR with profiles and regression tests.
