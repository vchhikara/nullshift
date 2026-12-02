# Deterministic synthetic identity-change fixture

All identities, attributes, timing, rates and event causes are fictional. This is a mechanism-focused simulation, not a calibrated representation of an actual organization. No real HR data used. Python 3.9+ standard-library generator; the original baseline code is a research instrument, not the production stack.

## Design
One fictitious tenant, 3,000 initial identity records including 30 stable managers; six departments, five designation values, four locations, active/inactive status. Managers are valid synthetic IDs and assigned by department. Normal weekday/weekend and early-quarter variations, promotions, department/manager reassignment, relocation, termination and activation. Legitimate title revision, department reorganization, relocation and acquisition-like activation burst test false holds. Acquisition is simplified to activating existing inactive identities, not a full merger/new-identity simulation. The population ID set is fixed; joiners/leavers are simulated as activation/inactivation, not true external account creation/deletion. Manager identities remain stable.

The intended state follows normal and authorized changes; injected faults do not modify that state. Mass incorrect designation (exactly 1,000 employees), correlated title/department/manager corruption, missing location, duplicate/replayed IDs, 14-day delayed stale events, mass incorrect termination, gradual 7-day corruption ramp, incomplete delivery. Valid high-volume title revision deliberately resembles a fault in volume. These scenarios are manually chosen and more separable than real incidents in some respects (explicit ERR values). They do not cover all possible corruptions, especially indistinguishable same-distribution errors, multi-tenant evolution and full snapshot semantics. Delayed event is synthetic stale input, not reconstructed actual earlier source transaction.

## Files and semantics
- [generate.py](generate.py): deterministic generator with seed 1739; output includes the CSV files below.
- [validate.py](validate.py): truth replay, consistency and byte-level deterministic regeneration; [validation result](VALIDATION.json).
- [population.csv](fixture/population.csv): initial identity ID, designation, department, manager, location, employment_status. Empty manager denotes top-level manager.
- [observed_events.csv](fixture/observed_events.csv): raw simulated change feed, row/event ID, batch ID, identity ID, attribute, before/after strings, effective and receipt dates, department at emission. Duplicate IDs model replays. <NULL> is an explicit missing value token, not omission. A multi-attribute change has multiple rows.
- [intended_events.csv](fixture/intended_events.csv): trusted simulator truth; never detector input.
- [batch_metadata.csv](fixture/batch_metadata.csv): batch ID, date, active population before daily mutations, delivery_complete (synthetic source metadata). Active exposure is an approximation for overall rates including status activation; real denominators must be eligible per attr/operation.
- [batch_labels.csv](fixture/batch_labels.csv): scenario, injected fault label, row counts, chronological split; used only for evaluation.
- [generation-config.json](fixture/generation-config.json): seed, schedule and assumptions.

## Reproduce
```sh
python 08-Synthetic-Data-Generation/generate.py
python 08-Synthetic-Data-Generation/validate.py
python 12-Benchmarking/evaluate.py
```
Run from archive root. Regeneration overwrites the designated local fixture/results files; keep original ZIP for integrity verification. Use `--out` with a new directory for separate experiments. Baseline uses standard library; optional scikit-learn if already installed. No network, no real IGA connection, no external account effects.

## Next simulator experiments
Vary tenant count, population/exposure, new hires, acquisition with overlapping IDs/schema, reporting hierarchy depth, heterogeneity, seasonal year cycles, scheduled change tickets, synchronized outages, dependence, mixed snapshots/deltas, correlated errors, missing attributes and stale/replay artifacts. Add valid category corruption indistinguishable from legitimate changes, volume-preserving transition corruption, zero-day attacks, gradual changes and contaminated training. Use hierarchical rates and correlated event generation (P17, P27), then compare constrained generation with P35/L07 using authorized distributions. Keep scenario seeds distinct across train and evaluation; prevent learning scenario identifiers or synthetic error tokens. Validate invariants and use known truth without assuming realism.
