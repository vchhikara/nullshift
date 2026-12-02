# NullShift

NullShift is a private admission controller for HR identity changes. It holds suspicious HR batches before an IGA platform changes identities or grants access. A detector never releases a batch. Only an authorized decision bound to the exact payload does.

Status: bootstrap complete, waiting for the owner to say `START`. No application code exists yet.

## Where to look

| Need | File |
|---|---|
| Rules for contributors and the safety invariant | `CONTRIBUTING.md` |
| Component map | `PLAN.md` |
| ADR list, requirement-to-test map, acceptance scope, blockers | `docs/plan-detail.md` |
| Current state and next step | `Progress.md` |
| Decisions | `docs/adr/` |
| Architecture review and limits | `docs/review/architecture-redteam.md` |
| Environment and probe evidence | `docs/evidence/bootstrap-probes.md` |
| Threat model outline | `docs/threat-model/outline.md` |
| Research baseline (read-only) | `knowledge/INDEX.md` |
| Mission text | `the original project brief` |

No license has been chosen.
