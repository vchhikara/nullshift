# ADR-0002: PostgreSQL as transactional authority

Requirements: STO-01, STO-03, STO-05, STO-06, GOV-01..03, SEC-02

## Context

The control plane needs tenant-scoped keys, row security, short atomic decisions, outbox, locks and compare-and-set. Host has no root and no container runtime. Ubuntu postgresql-18 18.6 ran rootless (observed).

## Decision

Use PostgreSQL 18.x. Use psycopg 3 with SQLAlchemy Core and Alembic migrations. Use RLS with `FORCE ROW LEVEL SECURITY`, non-owner non-BYPASSRLS runtime roles (the rule covers runtime roles only; the backup role is a separate privileged identity that needs RLS bypass, with its own credential and audit), `SET LOCAL` tenant context and composite tenant foreign keys. Use COPY and set-based writes. No ML, no HTTP and no human wait inside a decision transaction. PostgreSQL is not the history scan engine.

## Rejected alternatives

- MySQL 8.4/InnoDB: docs search found no native row policy (inference). Tenant isolation would rely on views and query discipline. A fair workload comparison is not done and no speed claim is made.
- Distributed SQL: no measured need. Adds consensus and operations cost.
- SQLite: no concurrency or auth proof (STO-03).

## Conditions that would change this decision

A licensing or operations constraint. A required property that PostgreSQL fails in a measured test. A tenant count or write rate that one primary cannot serve, shown by profiling.
