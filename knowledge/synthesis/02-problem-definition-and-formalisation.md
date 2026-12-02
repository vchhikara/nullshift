## 2. Problem Definition and Formalisation

### 2.1 Scope and system model

Let tenant `t` contain stable identities indexed by `i`, authoritative sources indexed by `s`, and controlled attributes indexed by `a`. At time `u`, an identity state is a typed, versioned mapping

\[
X_i(u)=\{(a,x_{ia}(u),\;source,\;effective\_time,\;version)\}.
\]

An identity is an organization-scoped person or employment record with a stable correlation key; attributes are facts asserted about that identity (e.g., designation, department, manager, employment status). An authoritative source has explicit authority over specified attributes and employment domains, not necessarily the entire identity. Authority is established by a versioned mapping and precedence contract. An identity key must not be a mutable email address, title or display name.

A transition is an observed assertion `e=(t,s,i,a,x_old,x_new,source_version,event_id,effective_time,observed_time)`; canonical transitions are computed or validated against a known base state. Distinguish absent field, explicit null, deletion/tombstone, unchanged value, unknown value, and invalid value. Treat a rename of a category identifier differently from a change of job assignment if the source taxonomy can distinguish them.

A logical batch `B_k` is the entire source-defined unit of change, identified by tenant, source, sequence/generation, kind, completeness evidence and immutable payload. It is not an HTTP page or an arbitrary message-broker partition. A full snapshot asserts every relevant record within its declared authoritative scope at a consistent generation. A delta asserts ordered changes since an explicit source base, with an end marker and deletion semantics. A time window alone is not proof of completeness. A batch may be received in many parts, but only a sealed batch can be admitted.

Maintain distinct projections:

| State | Meaning | Can it drive target actions? |
|---|---|---|
| Source-observed `S_k` | Latest faithfully reconstructed HR assertions, including rejected assertions if useful for diagnosis | No |
| Verified reference `V_k` | Historical identity states/observations independently adjudicated for correctness; used for learning and baseline context | No, not by itself |
| Candidate `C_k` | Proposed state derived by applying a validated batch to the correct base, with explicit lineage | No |
| Approved `A_g` | Immutable generation that the release authority has authorized for publication | Yes, subject to current release eligibility |
| Applied `T_r` | Observed IGA or target state at a specific receipt/version | Already observed effects, not authority for new effects |
| Reconciled `R_g` | Approved generation whose defined downstream identity and effect contract has been checked against observations | Establishes the baseline for subsequent dependent delivery |

These states need not advance simultaneously. A rejected delta may advance `S_k` while `A_g` and `R_g` remain unchanged. An authorized release may advance `A_g` before `R_g` is established. A pending approved generation is not proof of successful provisioning; the system records the discrepancy. A training observation is separately marked verified, eligible, with a reproducible point-in-time feature definition. Neither approval nor an acknowledgement proves correctness.

For a full snapshot, `C_k = normalize(B_k)` and the canonical difference is computed against the relevant approved state. For a delta `D_k`, `C_k = apply(S_base,D_k)` only if source lineage is valid; admission additionally requires a well-defined transformation to the approved state. When these bases diverge, do not mechanically apply the delta to `A_g`. Require a corrected complete snapshot or an explicitly authorized, recomputed rebasing plan (Section 10). The canonical difference `Δ_k=diff(A_g,C_k)` describes the exact identity mutations that could be exposed to the IGA. Observed-event features and proposed-mutation features are both useful; label their bases rather than silently substituting one for the other.

### 2.2 Detection unit and exposure

A cohort is a versioned set of identities sharing a meaningful contextual attribute or relation (department, grade, employment type, location, manager subtree, business unit). Define cohort membership **before** the batch being scored. Otherwise an erroneous department change can change its own denominator and hide the error. Use overlapping cohorts where appropriate, with a controlled family of comparisons and support counts. An organization is the outer statistical and governance scope; multiple sources sharing identity fields or policies require a common ordering domain.

For attribute `a`, cohort `c`, source `s` and batch `k`, define the eligible pre-batch population `E_{k,a,c}` and distinct changed count

\[
n_{k,a,c}=|E_{k,a,c}|,\qquad
Y_{k,a,c}=\sum_{i\in E_{k,a,c}}\mathbf 1[x_{ia}^{\mathrm{old}}\ne x_{ia}^{\mathrm{new}}],\qquad
r_{k,a,c}=Y_{k,a,c}/n_{k,a,c}.
\]

For multiple events on a single attribute in a logical batch, separately retain ordered transition-event counts and net changed-identity counts. Distinct employees touched by any change are counted once. Eligibility depends on the event: active employees for ordinary title movements if source rules require it, all eligible employed/inactive persons for relevant status transitions, newly joined identities for creations, and actually present records for feed completeness metrics. A zero denominator is undefined/not applicable, not a zero-rate observation. Missing exposure is an evidence failure, not a reason to silently substitute `1`.

For unequal time intervals, normalize against employee-time exposure `L = sum_i eligible_duration_i` where event intensity rather than a bounded changed-person probability is being modeled. Do not apply a binomial model to unbounded repeated events or to a mixture of creation and existing-employee changes without defining their population at risk.

| Same observed change count | Relevant exposure | Rate and interpretation |
|---|---:|---|
| 100 employees in a 1,000-person eligible population | 1,000 | 10%; potentially extraordinary, depending on calendar and historical distribution |
| 100 in 100,000 | 100,000 | 0.1%; could be ordinary at organization scale |
| 100 in a 120-person department | 120 | 83.3% locally; strong concentration even if aggregate rate is small |
| 100 distributed across departments | Cohort-specific counts and exposures | Compare each rate with expected exposure and cohort behavior; total alone cannot discriminate |

Use detection at the individual record, attribute, old-to-new transition, correlated attribute set, cohort, hierarchy/subgraph, batch, temporal episode and organization levels. The batch is the decision unit; records and subgroups localize evidence. A marginal outlier detector over employee snapshots misses simultaneous ordinary-looking transitions, dependencies and completeness errors. Conversely, batch aggregation can dilute a dangerous change to a critical identity. The system needs both levels without treating employee unusualness as suspicion of the employee.

### 2.3 Anomaly, integrity, risk and uncertainty

An integrity violation is a demonstrable breach of the input contract or mandatory invariant (for example, conflicting sequence/digest, missing required part, impossible reference, invalid manager cycle). Statistical novelty is deviation from a historical conditional distribution; an anomaly is an observation or pattern selected for investigation by a scoring and decision procedure. Neither establishes a fault. Operational impact is the set and severity of predicted downstream changes attributable to admitting `Δ_k`. Detection uncertainty expresses limited evidence, baseline support, out-of-distribution inputs, ambiguous business context, stale policy information and model limitations.

Quarantine is a durable prevention of publication, with evidence available for authorized review. Authorized release is a policy-compliant, explicitly recorded admission of one immutable version of the batch or release plan. Rejection forbids that plan and requires correction or reconciliation of dependent source state; it is not reversal of already applied operations. Concept drift is a change in the distribution or generating relationship of observations across time. A change in `P(X)` need not imply corruption or a change in `P(fault|X)`; distinguish distribution drift from changes in the relationship between observed features and harmful outcomes.

Formally, let `F` denote a corrupt source event and `L` a legitimate planned event. If `P(Z|F)=P(Z|L)` for all detector observations `Z` under a matched scenario, a classifier using only `Z` has no distinguishing likelihood ratio. With equal class priors, its minimum conditional error is 1/2; with unequal priors, an optimal rule may simply choose the more probable class. When two specific candidate histories have identical observables, deterministic decisions on those observables must also be identical. Adding more transformations of the same data cannot supply missing information. Independent change authorization, source-owner corroboration, verified policy context and target impact are therefore different evidence channels, not merely additional anomaly features. This is a mathematical consequence of the observation boundary, consistent with the collective/contextual anomaly taxonomy in [Chandola, Banerjee and Kumar](https://doi.org/10.1145/1541880.1541882).

