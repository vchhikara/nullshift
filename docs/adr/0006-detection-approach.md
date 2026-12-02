# ADR-0006: Contextual detector bank with Isolation Forest challenger

Requirements: ML-01..09, OPSML-01..04, SIM-03..05

## Context

Suite A missed all gradual corruption. Suite B ranking depended on population and calibration. No champion is justified.

## Decision

Build a bank of exposure-normalized count/rate models, robust residuals, smoothed categorical transitions and distributions, graph integrity checks and cumulative detectors. Build Isolation Forest as a challenger. Calibrate the combined policy. Impact and uncertainty stay separate from the anomaly score. Deterministic integrity rules hold regardless of score. Cold cohorts abstain.

## Rejected alternatives

- Single model as champion: not supported by evidence.
- Deep or graph neural models: deferred until a measured gain.

## Conditions that would change this decision

Prospective held-out results that show a different design wins at matched hold budgets.
