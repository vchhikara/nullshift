# Executive engineering decision

**Recommended reference architecture:** batch-first, tenant-partitioned, modular application with an independently enforced release authority. The first build is a CPU-based statistical/ML research prototype; the production gate owns the only route to IGA. Separate business intent, anomaly evidence, downstream impact and release permission. A daily incoming data artifact is not automatically an authorized mutation.

### Why the design is credible

- Real IGA products connect attribute changes to lifecycle and access decisions (S02) and use quarantine for accidental deletes or unhealthy provisioning (S01, S27). These are documented vendor behaviors, not an endorsement of this design or proof of an ML feature.
- Google SRE's staged mutation pattern (S03) and AWS transactional outbox guidance (S04) address incorrect writes and dual-write failures; SCIM's partial-error semantics (S05) make an external all-or-nothing promise unsafe.
- Seasonal robust residuals (S07), forecasting abstractions (S06), isolation models (S10, S11), statistical drift monitoring (S13, S14) and data validation (S12) provide complementary mechanisms. ADBench (S09) supports comparison by anomaly type rather than assuming one universal winner. None validates accuracy on enterprise HR.

### Key engineering properties

- Ingestion writes immutable raw bytes and manifest, validates completeness, stages canonical deltas against the last reconciled state. Absence from a partial feed is not a termination.
- Detectors run without write credentials. A signed, version-bound assessment and deterministic policy produce pass, hold, review or invalid. A separate dispatcher only reads committed release authorizations. Source-side and downstream alternate paths must be blocked or reconciled; otherwise no safety guarantee.
- Per-tenant/cohort historical rates, transition surprises, distribution changes, graph invariants and time-window signals cover different fault modes. Combine only after independent calibration. A rank score is not a probability of an HR fault.
- Severity is a separate policy-aware simulation of access additions, removals, privilege escalation, SoD conflicts and workflow effects. Even routine-looking high-impact changes can require approval. Human approval is not evidence of source correctness; training requires verified outcomes.
- Hold access grants and bulk risky mutations on uncertainty. Time-critical verified revocations need an independently governed emergency path; blocked leavers are themselves a security risk.

### Evidence boundary

The package contains actual synthetic experiments and safety-gate unit tests, not a validated enterprise product. The experiments show material detector differences by seed and scale, including rank saturation and false quarantine exceeding the validation budget under shift. No real HR/IGA data, integration, load test, reviewer study, independent security audit or downstream recovery drill was available. The 1M benchmark attempt timed out; the reference architecture still describes the tier and its evaluation protocol. See EXPERIMENT-REPORT.md before interpreting results.

### First milestone

Reproduce the baseline, fix calibration and scenario weaknesses without inspecting a new held-out test set, implement authoritative source/target contracts and run shadow-only replay using approved history. Do not enable automatic delivery until end-to-end gate invariants and operational objectives pass.
