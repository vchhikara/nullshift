### 9.4 Explicit decision policy

The decision engine produces a reasoned proposal, never effects. Use precedence rules rather than a single weighted score. A policy has tenant/domain, version, scope, valid-from/until, allowed automated actions, anomaly evidence requirements, governance impact limits, uncertainty rules, required independent confirmations/quorum and emergency exclusions. Changes to policy require audited approval and prospective evaluation, not hidden threshold tuning. Fixed policy limits (e.g. forbidden privileged grant combinations, maximum permissible unreviewed destructive actions) are legitimate independent controls; adaptive statistical boundaries answer different questions.

| Condition | Result | Review/release semantics |
|---|---|---|
| Invalid authentication, structural integrity, inconsistent source generation, stale predecessor or prohibited action | `INVALID/HOLD_INCOMPLETE` or nonreleasable policy block | Correct source, contract or policy through separately authorized process; no reviewer override of integrity failure |
| Valid but assessment/model unavailable, insufficient support, out-of-distribution mapping or unresolved policy coverage | `HOLD_UNCERTAIN` | Repair dependency or gather independently corroborated evidence; reassess exact batch; human release only if explicit governance permits and all mandatory data/impact requirements satisfied |
| Strong anomaly, high-impact change or critical action needing confirmation | `QUARANTINED` | Source-owner corroboration and policy-defined reviewer quorum; deny unauthorized effects even if ML rank is low |
| Statistically extreme but legitimate plan with verified scope/digest and allowed effects | `QUARANTINED` until required authorized review, or narrowly preauthorized workflow under explicit policy | Approval of exact plan, not generic exemption. Record unusual observation; training eligibility remains separate. |
| Valid, supported, ordinary evidence, complete low-impact estimate, policy permits | `AUTO_ELIGIBLE` | Release authority rechecks pinned state, evidence and policy, then records machine authorization explicitly |
| Authorized rejection or expired/superseded assessment | No release | Retain evidence; corrected new batch/reassessment required; no timeout pass |

Example: routine-looking manager change creates a privilege inheritance cascade. Even if detector scores are unremarkable, impact policy holds. Conversely a mass promotion matching a verified HR change plan may be unusual but permissible after review; not automatically valid because someone attaches a ticket. Verify ticket identity, scope, dates, approved mapping and exact changed population/operations; require independent authority rather than a self-declared `planned=true` field from the same potentially faulty source.

