# Gap register (2026-12-05)

Source: three outside reports written by a session that could read only the GitHub repository (project report, requirements fit report, tech stack report). The owner excluded two findings on purpose: the UI image that differs from the product, and the real IGA and real HR data that wait for a later phase.

Each item was checked against this repository at commit `d0565aa`. Columns: **Gap Now?** is Yes while the gap still exists and No after a fix or when the item was never a gap. **Kind** is defect, design limit or minor. **Status** is Fixed, Residual, Deferred or Not needed. Residual means the work ran and a limit stays (for example a recall target not reached, a platform duty or a hardware limit), so Gap Now stays Yes. Deferred applies to items that need something that does not exist yet: G7 (a production setup), F11 (a real HR field set) and F15 (a real IGA role model). The owner ordered on 2026-12-05 that every other item is Open and done now.

The first check used four verdict words (Yes, Partly, Unverified, No). The tables now show the current state only. Partly items (B10, E9, E2) count as Yes until fully fixed.

Runs done on 2026-12-05: a probe through the real seal, assess and detail flow (B1), a replay of dev seed 1001 through the stream path and the live path (A1, A2), a zero-headcount call (F12), and the full test suite (596 passed, 13 skipped because Keycloak was off, 459 s). The probe file was deleted.

Totals at the first check (commit `d0565aa`): 63 Yes, 2 Partly, 5 No. Gap Now on 2026-12-05: 52 Yes, 18 No (13 fixed, 5 never a gap). Final state on 2026-12-06: 8 Yes (7 Residual, 1 Deferred) and 62 No (56 Fixed, 6 not needed). Details of each residual are in `docs/plan-detail.md`.

## A. Live scoring differs from the tested scoring

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| A1 | No | defect | Fixed | `review/assess.py` builds a fresh `Extractor` for each batch. Transition counts start empty, so each title or department change counts as rare. Replay: mean `n_rare_title` 15.09 live against 6.35 in the stream. |
| A2 | No | defect | Fixed | Novel categories come from the base snapshot only. |
| A3 | No | defect | Fixed | Live assessment passes `plans=[]`. GOV-06 is "not done". |
| A4 | No | design limit | Fixed | CUSUM is not in `COMBINED` and its state is not saved. |
| A5 | No | defect | Fixed | No repo test replays the stream path and the live path. |
| A6 | No | defect | Fixed | The base can be older than yesterday. No elapsed-day normalization. |

## B. Review screens and review API

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| B3 | No | minor | Fixed | The Rust page says "out of 1" (`pages.rs:497`). Scores can exceed 1. |
| B4 | No | defect | Fixed | "Why it was held" and the recommend wording show when `hold=false`. |
| B5 | No | defect | Fixed | Reasons use all-history p95. The score uses the weekday context. |
| B6 | No | defect | Fixed | A forest-only score can show no reasons. |
| B7 | No | defect | Fixed | The score is a rank score that saturates. It has no probability meaning and no impact term. |
| B8 | No | defect | Fixed | Confirmed by a read-only helper check and by me: `ns_assessment_current` and `recommend` never read `batch.state`, and any older assessment with the same version, digest and champion passes. Low risk, because approve refuses a non-held batch. |
| B9 | No | minor | Fixed | The Rust list loads at most 1,000 batches. The page tells the user. Minor. |
| B10 | No | minor | Fixed | The Python service and the gateway have no per-client rate limit (API-04 not done). The gateway page size is server config, so no client cap is needed. |

## C. Release safety and the trust boundary

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| C1 | No | defect | Fixed | The `ns_decision_bind` trigger checks the champion and assessment. It does not check the recommendation. Only `auth.release.approve` does. A caller with the `ns_release` credential can call the kernel directly. Low risk. |
| C2 | No | defect | Fixed | Label verification compares names (`l.verifier <> d.reviewer`). Release separation uses subject IDs. |
| C3 | No | design limit | Fixed | Row-level security trusts the service to set the tenant. |
| C4 | No | design limit | Fixed | No urgent revoke-only path. ADR-0012 is "Proposed". |
| C5 | No | defect | Fixed | No code abandons an expired approval (7 days). Only ADR-0012 point 7 proposes it. |
| C6 | No | defect | Fixed | The worker leaves `manual_after=None`. The reconciler never selects `manual_recovery`. |
| C7 | No | defect | Fixed | `publisher.op_id` has no domain input. The `operation` key is `(tenant_id, id)`. |
| C8 | No | minor | Fixed | The health check allows `3 * interval + 30` seconds. The record updates at cycle end. |

## D. Alerts and review workload

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| D1 | No | defect | Fixed | `deploy/alerts.yml` has five operational rules. No rule for an anomalous score. |
| D2 | No | design limit | Fixed | No alert receiver or acknowledgement is proven. The rules are not loaded into Prometheus. |
| D3 | No | defect | Fixed | A source that never delivered gives -1. The rule `> 7200` never fires. |
| D4 | No | defect | Fixed | The freshness gauge takes one maximum over all sources. |
| D5 | No | design limit | Fixed | Every batch is held. Owner decision (GOV-06). No reviewer accuracy or latency data. |
| D6 | No | defect | Fixed | Drift and unsupported-cohort gauges are not built (`metrics.py:91`). |

## E. Orchestration and learning

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| E1 | No | design limit | Fixed | No scheduled worker polls HR, seals or assesses. |
| E2 | No | defect | Fixed | A new tenant has no first model. A batch stays `sealed`. `runbooks/add-a-tenant.md:23` says "held". |
| E3 | No | design limit | Fixed | No retraining schedule and no drift trigger. |
| E4 | No | defect | Fixed | No label, promote or rollback endpoint in `review/app.py`. |
| E5 | No | defect | Fixed | The runner reads `max_fraction` from its spec. `training_policy` is read nowhere in `src`. |
| E6 | No | defect | Fixed | `training_eligible` takes the latest assessment and ignores `decision.assessment_id`. It accepts `approved` and `publishing`. |
| E7 | No | defect | Fixed | `bounded` skips only training-anchor dates. Duplicate new dates and calibration-anchor dates pass. |
| E8 | No | defect | Fixed | `shadow.compare` compares totals only. No family, severity or case check. |
| E9 | No | defect | Fixed | The promote function checks the pointer generation. It does not check the champion named in the gate report. |
| E10 | No | design limit | Fixed | A wrong "clean" label can poison retraining. One contamination test exists. |
| E11 | No | design limit | Fixed | A label that changes after promotion needs a new fit or a rollback. |
| E12 | No | design limit | Fixed | One model per tenant, even with several domains. |

## F. Detection quality (synthetic data)

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| F1 | Yes | design limit | Residual | Fault-day recall at the 1% budget: 696 of 1,039 (67%). 95% recall needs about 24% false holds. |
| F2 | Yes | design limit | Residual | Gradual 332 of 629 (52.8%). Mass status 80.7%. |
| F3 | Yes | design limit | Residual | The served combined score holds 631 of 1,039 (about 61%). |
| F4 | Yes | design limit | Residual | Legitimate and repair days: 9 of 28, 13 of 19, 205 of 271 held. |
| F5 | No | defect | Fixed | The test mix has many fault days (754 normal, 1,039 fault). The quiet-normal rate leaves out legitimate and repair days. |
| F6 | No | none | Not needed | Hidden configurations were fingerprinted. They were not independently blinded. |
| F7 | No | minor | Fixed | Gradual episodes: 79 in `hidden2-counts.json`, 85 in the README. README and `test-report.json` differ (236 and 225, 80 and 79). Only 79 and 85 were checked. |
| F8 | No | none | Not needed | The final results key episodes by `(config, id)` (README line 43). |
| F9 | No | design limit | Fixed | The evaluation pools calibration across configurations. Live serving uses per-tenant calibration. From the report. |
| F10 | No | defect | Fixed | helper search: no test injects a single privileged identity change. `test_impact.py` covers a mixed batch. |
| F11 | No | design limit | Fixed | `canon.FIELDS` has six fields. No location, tenure or custom attributes. Three weekday contexts. No holiday or promotion calendar. Built on synthetic fields. No real HR feed tested. No measured detection gain. |
| F12 | No | defect | Fixed | Zero headcount raises `ZeroDivisionError` in `score_raw`. `evidence.build` scores before it reports abstention. |
| F13 | No | defect | Fixed | The 60-row minimum counts fitting rows. Several rows can share one day. |
| F14 | No | defect | Fixed | helper search: no test gives one feature vector to two models and expects different holds. |
| F15 | No | design limit | Fixed | The impact policy `roles-1` is a toy title rule. No real entitlement mapping. Built as a synthetic entitlement catalog (ent-1). Not a real IGA model. |

## G. Scale, storage and operations

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| G1 | No | design limit | Fixed | Materialization is in memory. The gateway reloads the artifact for each page. Peak RSS at 1M rows: about 3.5 GiB. |
| G2 | Yes | design limit | Residual | The 1M run used a 6-hour IGA timeout. The worker limit is 300 seconds. Service limits: 512 MiB (review, publisher, reconciler), 256 MiB (Rust UI). |
| G3 | Yes | design limit | Residual | No multi-tenant, saturation or soak test. No 1M sparse-delta run. Two tenant, saturation and 1M delta runs pass. The 30 minute soak fails the memory rule (1.70x). Cause not found. |
| G4 | No | design limit | Fixed | No WAL archive. Restore has no atomic rollback across storage. |
| G5 | Yes | design limit | Residual | No encryption at rest. No independent immutable audit store. Encryption is on by default and an independent audit store exists. A same-host key is not a KMS. A same-user store is not WORM. |
| G6 | No | minor | Fixed | Orphan artifact files remain after failed transactions. From the report. |
| G7 | Yes | design limit | Deferred | Sessions live in process memory. Production OIDC and TLS are unverified. |
| G8 | No | minor | Fixed | Health load tests do not cover signed-in browsing or decisions. Minor. |
| G9 | No | none | Not needed | A measurement note. The two `/readyz` endpoints do different work. |
| G10 | No | none | Not needed | Designed 503 backpressure at 300 clients. |

## H. Reporting limits

| # | Gap Now? | Kind | Status | Item and evidence |
|---|---|---|---|---|
| H1 | No | none | Not needed | A limit of the reports. The suite was run on 2026-12-05. |
| H2 | No | minor | Fixed | The sparse 1M-employee research experiment has no completed result. Outside the runtime. Minor. |
| H3 | No | none | Not needed | The hidden seeds are private by design. |

## Fix scope

The work covers every item marked Yes or Partly (62 items), after the three Unverified items are checked. Items marked No need no fix. The excluded findings (real IGA, real HR data, UI image) stay out of scope. Some Yes items are owner decisions or design limits (D5, C3, B7, G4, G5). They get a documented owner decision, and code only where the owner asks for it.

## Status log

- 2026-12-05 wave 1: B1, B2, B3, B4 and F12 fixed. Tests: `tests/safety/test_review_real_assessment.py` (3), Rust `change_tests` (2). The detail routes now open for real assessments, show old and new values (manager values as keyed pseudonyms, first 1,000 rows only) and the heading reads "What the detector found".
- 2026-12-05 safety wave: C1, C6, C7, E5, E6 and E7 fixed (migrations 0009 and 0010). C5 stays open and needs an ADR. Tests: `tests/gov/test_gap_review_safety.py`, `tests/opsml/test_eligibility.py`, `tests/safety/test_push_delivery.py`.
- 2026-12-05 status table update: D3 and D4 (per-source freshness and the never-delivered alert) were fixed in wave 1 and are now marked. C5 stays open and needs an ADR first. Mutation run for the new entries not done yet.
- 2026-12-05 owner decisions locked for 16 items (reviewer record linked above). Status changed to Deferred for 14 and Open for B7 and F5. Gap Now is unchanged.
- 2026-12-05 owner order: every Deferred item becomes Open and is done now, except G7 (needs a production setup). Open 51, Deferred 1 (G7). The reviewer record still describes the recommended approach for each item.
- 2026-12-05 owner rule: items that need a real HR field or a real IGA model stay Deferred. F11 and F15 go back to Deferred. Open 49, Deferred 3 (G7, F11, F15).
- 2026-12-05 the owner took the decisions, so the Kind value "owner decision" is gone. B7 and F5 are defects. The other former owner-decision items are design limits, and H2 stays minor.
- 2026-12-05 finish phase: all 49 open items were worked in six streams and merged. Fixed 54. Residual (Gap Now stays Yes): F1 to F4 (the retune protocol ran, recall at the 1% budget went from 837 to 857 of 1,228 on 12 hidden configurations, no target reached, live false holds rose from 15 to 21 of 892), F6 (process-blinded only, a second person is the residual), G5 (KMS and WORM storage belong to the platform), G2 and G3 (measured on this host, a longer run at real IGA speed needs more hardware). Deferred: G7, F11, F15.
- 2026-12-06 owner order (ADR-0017): F6 removed from the scope (synthetic data, Not needed). F11, F15, G3 and G5 were built in three streams and merged. F11 and F15 are Fixed on synthetic data with no measured detection gain. G3 and G5 stay Residual: the 30 minute soak fails the memory rule (1.70x, cause not found), and a same-host key is not a KMS and a same-user store is not WORM. Final: Fixed 56, Residual 7 (F1 to F4, G2, G3, G5), Not needed 6, Deferred 1 (G7). Gap Now Yes 8, No 62.
- 2026-12-06 router closed out: router v2 (family checks joined by OR, with a second privileged exposure check) is merged to main. Second fresh draw: five families caught every fault day, mapping change 128 of 129, union false holds 11.3% live and 6.8% stream. The owner accepted the one missed day. F1 to F4 stay Residual: the data is synthetic and the margin rule gives margin 0 when the tuning data separates perfectly.
