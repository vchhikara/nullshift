# Gap register (2026-12-05)

Source: three outside reports written by a session that could read only the GitHub repository (project report, requirements fit report, tech stack report). The owner excluded two findings on purpose: the UI image that differs from the product, and the real IGA and real HR data that wait for a later phase.

Each item was checked against this repository at commit `d0565aa`. Verdict words:

- **Yes**: real gap in the project.
- **Partly**: real gap, smaller than the report says.
- **Unverified**: not confirmed yet.
- **No**: not a gap. No fix needed.

Runs done on 2026-12-05: a probe through the real seal, assess and detail flow (B1), a replay of dev seed 1001 through the stream path and the live path (A1, A2), a zero-headcount call (F12), and the full test suite (596 passed, 13 skipped because Keycloak was off, 459 s). The probe file was deleted.

Totals: 63 Yes, 2 Partly, 0 Unverified, 5 No. Fix status on 2026-12-05: 13 items fixed (B1, B2, B3, B4, C1, C6, C7, D3, D4, E5, E6, E7, F12), 1 partly fixed (E2), 56 open (B8, F10 and F14 were confirmed as Yes on 2026-12-05).

## A. Live scoring differs from the tested scoring

| # | Gap? | Item and evidence |
|---|---|---|
| A1 | Yes | `review/assess.py` builds a fresh `Extractor` for each batch. Transition counts start empty, so each title or department change counts as rare. Replay: mean `n_rare_title` 15.09 live against 6.35 in the stream. |
| A2 | Yes | Novel categories come from the base snapshot only. |
| A3 | Yes | Live assessment passes `plans=[]`. GOV-06 is "not done". |
| A4 | Yes | CUSUM is not in `COMBINED` and its state is not saved. |
| A5 | Yes | No repo test replays the stream path and the live path. |
| A6 | Yes | The base can be older than yesterday. No elapsed-day normalization. |

## B. Review screens and review API

| # | Gap? | Item and evidence |
|---|---|---|
| B3 | Yes | The Rust page says "out of 1" (`pages.rs:497`). Scores can exceed 1. **Fixed 2026-12-05 (wave 1).** |
| B4 | Yes | "Why it was held" and the recommend wording show when `hold=false`. **Fixed 2026-12-05 (wave 1).** |
| B5 | Yes | Reasons use all-history p95. The score uses the weekday context. |
| B6 | Yes | A forest-only score can show no reasons. |
| B7 | Yes | The score is a rank score that saturates. It has no probability meaning and no impact term. |
| B8 | Yes | Confirmed by a read-only helper check and by me: `ns_assessment_current` and `recommend` never read `batch.state`, and any older assessment with the same version, digest and champion passes. Low risk, because approve refuses a non-held batch. |
| B9 | Yes | The Rust list loads at most 1,000 batches. The page tells the user. Minor. |
| B10 | Partly | The Python service and the gateway have no per-client rate limit (API-04 not done). The gateway page size is server config, so no client cap is needed. |

## C. Release safety and the trust boundary

| # | Gap? | Item and evidence |
|---|---|---|
| C1 | Yes | The `ns_decision_bind` trigger checks the champion and assessment. It does not check the recommendation. Only `auth.release.approve` does. A caller with the `ns_release` credential can call the kernel directly. Low risk. **Fixed 2026-12-05 (safety wave, migration 0009).** |
| C2 | Yes | Label verification compares names (`l.verifier <> d.reviewer`). Release separation uses subject IDs. |
| C3 | Yes | Row-level security trusts the service to set the tenant. |
| C4 | Yes | No urgent revoke-only path. ADR-0012 is "Proposed". |
| C5 | Yes | No code abandons an expired approval (7 days). Only ADR-0012 point 7 proposes it. |
| C6 | Yes | The worker leaves `manual_after=None`. The reconciler never selects `manual_recovery`. **Fixed 2026-12-05 (safety wave, migration 0010).** |
| C7 | Yes | `publisher.op_id` has no domain input. The `operation` key is `(tenant_id, id)`. **Fixed 2026-12-05 (safety wave).** |
| C8 | Yes | The health check allows `3 * interval + 30` seconds. The record updates at cycle end. |

## D. Alerts and review workload

| # | Gap? | Item and evidence |
|---|---|---|
| D1 | Yes | `deploy/alerts.yml` has five operational rules. No rule for an anomalous score. |
| D2 | Yes | No alert receiver or acknowledgement is proven. The rules are not loaded into Prometheus. |
| D3 | Yes | A source that never delivered gives -1. The rule `> 7200` never fires. **Fixed 2026-12-05 (wave 1).** |
| D4 | Yes | The freshness gauge takes one maximum over all sources. **Fixed 2026-12-05 (wave 1).** |
| D5 | Yes | Every batch is held. Owner decision (GOV-06). No reviewer accuracy or latency data. |
| D6 | Yes | Drift and unsupported-cohort gauges are not built (`metrics.py:91`). |

## E. Orchestration and learning

| # | Gap? | Item and evidence |
|---|---|---|
| E1 | Yes | No scheduled worker polls HR, seals or assesses. |
| E2 | Yes | A new tenant has no first model. A batch stays `sealed`. `runbooks/add-a-tenant.md:23` says "held". **Partly fixed:** runbook wording fixed (wave 1). The first-model command is still open. |
| E3 | Yes | No retraining schedule and no drift trigger. |
| E4 | Yes | No label, promote or rollback endpoint in `review/app.py`. |
| E5 | Yes | The runner reads `max_fraction` from its spec. `training_policy` is read nowhere in `src`. **Fixed 2026-12-05 (safety wave, migration 0009).** |
| E6 | Yes | `training_eligible` takes the latest assessment and ignores `decision.assessment_id`. It accepts `approved` and `publishing`. **Fixed 2026-12-05 (safety wave, migration 0009).** |
| E7 | Yes | `bounded` skips only training-anchor dates. Duplicate new dates and calibration-anchor dates pass. **Fixed 2026-12-05 (safety wave, migration 0009).** |
| E8 | Yes | `shadow.compare` compares totals only. No family, severity or case check. |
| E9 | Partly | The promote function checks the pointer generation. It does not check the champion named in the gate report. |
| E10 | Yes | A wrong "clean" label can poison retraining. One contamination test exists. |
| E11 | Yes | A label that changes after promotion needs a new fit or a rollback. |
| E12 | Yes | One model per tenant, even with several domains. |

## F. Detection quality (synthetic data)

| # | Gap? | Item and evidence |
|---|---|---|
| F1 | Yes | Fault-day recall at the 1% budget: 696 of 1,039 (67%). 95% recall needs about 24% false holds. |
| F2 | Yes | Gradual 332 of 629 (52.8%). Mass status 80.7%. |
| F3 | Yes | The served combined score holds 631 of 1,039 (about 61%). |
| F4 | Yes | Legitimate and repair days: 9 of 28, 13 of 19, 205 of 271 held. |
| F5 | Yes | The test mix has many fault days (754 normal, 1,039 fault). The quiet-normal rate leaves out legitimate and repair days. |
| F6 | Yes | Hidden configurations were fingerprinted. They were not independently blinded. |
| F7 | Yes | Gradual episodes: 79 in `hidden2-counts.json`, 85 in the README. README and `test-report.json` differ (236 and 225, 80 and 79). Only 79 and 85 were checked. |
| F8 | No | The final results key episodes by `(config, id)` (README line 43). |
| F9 | Yes | The evaluation pools calibration across configurations. Live serving uses per-tenant calibration. From the report. |
| F10 | Yes | helper search: no test injects a single privileged identity change. `test_impact.py` covers a mixed batch. |
| F11 | Yes | `canon.FIELDS` has six fields. No location, tenure or custom attributes. Three weekday contexts. No holiday or promotion calendar. |
| F12 | Yes | Zero headcount raises `ZeroDivisionError` in `score_raw`. `evidence.build` scores before it reports abstention. **Fixed 2026-12-05 (wave 1).** |
| F13 | Yes | The 60-row minimum counts fitting rows. Several rows can share one day. |
| F14 | Yes | helper search: no test gives one feature vector to two models and expects different holds. |
| F15 | Yes | The impact policy `roles-1` is a toy title rule. No real entitlement mapping. |

## G. Scale, storage and operations

| # | Gap? | Item and evidence |
|---|---|---|
| G1 | Yes | Materialization is in memory. The gateway reloads the artifact for each page. Peak RSS at 1M rows: about 3.5 GiB. |
| G2 | Yes | The 1M run used a 6-hour IGA timeout. The worker limit is 300 seconds. Service limits: 512 MiB (review, publisher, reconciler), 256 MiB (Rust UI). |
| G3 | Yes | No multi-tenant, saturation or soak test. No 1M sparse-delta run. |
| G4 | Yes | No WAL archive. Restore has no atomic rollback across storage. |
| G5 | Yes | No encryption at rest. No independent immutable audit store. |
| G6 | Yes | Orphan artifact files remain after failed transactions. From the report. |
| G7 | Yes | Sessions live in process memory. Production OIDC and TLS are unverified. |
| G8 | Yes | Health load tests do not cover signed-in browsing or decisions. Minor. |
| G9 | No | A measurement note. The two `/readyz` endpoints do different work. |
| G10 | No | Designed 503 backpressure at 300 clients. |

## H. Reporting limits

| # | Gap? | Item and evidence |
|---|---|---|
| H1 | No | A limit of the reports. The suite was run on 2026-12-05. |
| H2 | Yes | The sparse 1M-employee research experiment has no completed result. Outside the runtime. Minor. |
| H3 | No | The hidden seeds are private by design. |

## Fix scope

The work covers every item marked Yes or Partly (62 items), after the three Unverified items are checked. Items marked No need no fix. The excluded findings (real IGA, real HR data, UI image) stay out of scope. Some Yes items are owner decisions or design limits (D5, C3, B7, G4, G5). They get a documented owner decision, and code only where the owner asks for it.

## Status log

- 2026-12-05 wave 1: B1, B2, B3, B4 and F12 fixed. Tests: `tests/safety/test_review_real_assessment.py` (3), Rust `change_tests` (2). The detail routes now open for real assessments, show old and new values (manager values as keyed pseudonyms, first 1,000 rows only) and the heading reads "What the detector found".
- 2026-12-05 safety wave: C1, C6, C7, E5, E6 and E7 fixed (migrations 0009 and 0010). C5 stays open and needs an ADR. Tests: `tests/gov/test_gap_review_safety.py`, `tests/opsml/test_eligibility.py`, `tests/safety/test_push_delivery.py`.
- 2026-12-05 status table update: D3 and D4 (per-source freshness and the never-delivered alert) were fixed in wave 1 and are now marked. C5 stays open and needs an ADR first. Mutation run for the new entries not done yet.
