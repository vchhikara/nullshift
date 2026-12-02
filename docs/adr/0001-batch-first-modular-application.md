# ADR-0001: Batch-first modular application

Requirements: ING-01, ING-02, GOV-01, GOV-03, API-02

## Context

The decision unit is a complete sealed batch. The source sends daily snapshots or deltas. Release needs completeness, order and a single authority.

## Decision

Build one modular Python application with separate processes and credentials for ingestion, assessment, release, delivery, training and reconciliation. One logical release authority. No mandatory microservices. Keep the domain/application/infrastructure/interface layering (API-02).

## Rejected alternatives

- Streaming-first: partition-local windows do not prove batch completeness. More failure surface.
- Microservices with a broker: more cross-service recovery. No measured need.
- SQLite single process: no role boundary. Research only.

## Conditions that would change this decision

A source with continuous authoritative deltas and a latency target that batch cannot meet, shown by measurement. Then add incremental feature reduction before the seal. Release stays batch-complete.
