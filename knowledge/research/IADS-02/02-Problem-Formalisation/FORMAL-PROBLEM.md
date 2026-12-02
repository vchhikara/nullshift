# Formal problem definition

Let tenant u, authoritative source s, event time t, arrival time r, identity i, attribute a, old x and candidate y define delta e=(u,s,i,a,x,y,t,r,v). v is a monotonic source revision or snapshot generation. Let H(u,s,v) be the immutable payload manifest and C(u,t-) the last fully reconciled identity state (not last observed corrupt feed). B is a complete batch of candidate deltas or a versioned snapshot from which deltas are derived. I_t is all available pre-decision information: H, C, historical verified data, calendar, source revision, independently authenticated plans and policy version. No later labels or updated target state in I_t.

Define E_{g,a,t}=eligible employees or observed at-risk exposure before the batch, by tenant/cohort g, attribute a, time bucket t. C_{g,a,t}=number of distinct eligible employees whose a changed in that bucket; R=C/E for E>0; N_event=number of event records; N_employee=distinct employees. Keep separate denominator for joiners, leavers, active population and covered employees; if incomplete, exposure unknown, not zero. Different attributes can change for the same employee. Deduplicate by authoritative revision, event key and canonical field, not merely payload hash across different time buckets. For snapshot semantics detect inserts, updates, and missing only if complete and deletion policy permits. Preserve explicit null vs omitted vs unknown.

Candidate observations at each level:

| Grain | Observable | Typical failure |
|---|---|---|
| employee/attribute | changed field count, tenure, time since last change, missing/invalid state | improbable status oscillation or null title |
| transition | P(y given x,a,g,calendar), reversal and novelty | many same old-to-new transitions |
| department/location | distinct movers / eligible population, destination concentration | local HR mapping fault hidden globally |
| manager hierarchy | in/out degree, changed reports, chain depth, cycle/self-loop/missing reference | mass manager replacement or impossible graph |
| cohort | role/job family, country, business unit, source system, transition distribution | local concentration and sparse cohort uncertainty |
| batch | count, rate, correlated attribute set, affected identity count, simulated access effects | upstream rule rollout |
| window | 1/7/28-day rate, recurrence, EWMA residual, sequence of corrections | throttled corruption across batches |
| tenant | aggregate totals and hierarchical residuals | organisation-wide error |
| cross-tenant | platform health, tenant-normalized drift, privacy-safe operational metrics | connector version incident across tenants; no pooled raw HR by default |

Statistical hypothesis H0: conditional distribution of features F(B) given I_t is consistent with historical verified normal behavior for that tenant/context; alternative: some component differs. This is not the same as latent integrity label Z in {legitimate, upstream fault, unknown}, nor policy impact D. For instance, both planned restructure and misapplied mapping can produce identical e's, counts, distributions and graph transitions. If p(X|Z=legitimate)=p(X|Z=fault) in an observational subset, no data-only classifier can beat the posterior prior-dependent Bayes decision there. More features of the same feed cannot identify causal intent. An independently authenticated change ticket, HR owner confirmation, comparison with source audit logs and authorized policy diff can change I_t. If evidence remains missing, abstain/hold; do not learn it as normal.

Define A(B) as historical tail/extremeness score, U as evidence quality (support, completeness, recency, calibration version, uncertainty), I(B) as impact vector, and D(B) as governance action in {invalid, hold, review, pass}. Anomaly may be an honest rare event; low anomaly can be dangerous (systematic corruption already learned or quiet privileged grant). No universal raw count threshold. An independently administered hard guardrail (schema integrity, SoD, emergency revocation policy, maximum allowed risk) is a safety policy, not a universal anomaly detector.

If reliable labels support fault probability q=P(Z=fault|I_t), choose decision minimizing conditional expected loss, e.g. release loss q L_harm, hold loss (1-q)L_delay + q L_containment + review cost. Add mandatory constraints and asymmetric harm; do not use q until calibrated on representative outcomes. Before labels, report evidence rank and impact separately; map to risk tier via explicit policy, not a pseudo-probability. Risk appetite, delay costs, regulatory retention and SLOs require tenant owner input.

### Illustrative exposure example (not measurement)

100 designation changes among 1,000 eligible employees is 10%; among 100,000 it is 0.1%. Even 0.1% could be extraordinary for an attribute rarely modified, or harmless around a scheduled promotion. Conversely 1 change to a highly privileged role may have high impact. Use expected counts conditional on calendar and exposure, not the population ratio alone.
