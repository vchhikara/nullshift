# ADR-0007: Independent mock HR and mock IGA; real IGA conditional

Requirements: GOV-08, GOV-09, ING-06, API-03, API-04

## Context

Mock-only success is not real-IGA proof. midPoint code is EUPL-1.2 (copyleft). Only a development tag was seen.

## Decision

Mock HR and mock IGA are separate processes with separate credentials and their own effect ledger. The mock IGA ledger has its own storage, separate from the NullShift database and roles. Delivery modes: see ADR-0009. A test oracle reads the ledger. Real stock connector validation is marked BLOCKED until a supported release, license position and isolation plan are confirmed.

## Rejected alternatives

- Same-database sink table: not independent.
- Skip real IGA: not allowed to claim it passed.

## Conditions that would change this decision

The owner confirms a midPoint release and legal position. Then plan the connector test.
