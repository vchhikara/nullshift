### 8.4 Transition and distribution models

Freeze a categorical vocabulary for each attribute and mapping regime, including explicit `UNKNOWN`, `OTHER` and allowed null categories. Let `C_{a,c,u,v}` be training transitions conditional on pre-state `u`, with total `C_{a,c,u}`. Use hierarchical Dirichlet smoothing/backoff, for example

\[
\hat P(v\mid a,c,u)=\frac{C_{a,c,u,v}+\lambda\,q(v\mid a,\mathrm{parent}(c),u)}{C_{a,c,u}+\lambda},\qquad
s(e)=-\log\hat P(v\mid a,c,u).
\]

`q` is a normalized parent distribution with positive mass for allowed unseen buckets; back off through attribute/source-level priors. `λ` and vocabulary policy are learned/frozen before testing; no query-dependent denominator. New valid raw categories map to the reserved bucket, preserving their raw identity for novelty evidence. For unbounded IDs model structural relations and contextual transition types (same team, cross-team, manager newly eligible, subtree changes) rather than huge full transition matrices. Compute separately the conditional probability of *changing* given eligibility and the destination distribution conditional on changing; otherwise frequency of movement and destination surprise are confounded. Aggregate event surprisal by count-adjusted upper quantile, mean, fraction high, critical subset and top contributing transitions. Common wrong transitions may have low surprise; policy impact and contextual corroboration remain essential.

For a discrete feature distribution `P` from the candidate and a matched reference `Q` on common support, use total variation and Jensen-Shannon divergence:

\[
D_{TV}(P,Q)=\tfrac12\sum_v |p_v-q_v|,\quad M=(P+Q)/2,
\]
\[
D_{JS}(P,Q)=\tfrac12 D_{KL}(P\|M)+\tfrac12 D_{KL}(Q\|M).
\]

With natural logarithms, JS divergence is bounded by `ln 2` and symmetric (its square root is a metric). Zero terms are handled by convention; empirical estimates for rare categories are unstable. Report effect size and support, not just a significance value that becomes tiny for enormous populations. Conditional cohort and transition distributions should be compared at fixed schema/context using smoothing and minimum support; assess expected null variability through historical replay or appropriate block resampling. Exact counts for high-impact minorities are mandatory. A classifier two-sample test (train a classifier to distinguish past/current examples; evaluate on held-out groups) is a challenger for joint distribution change; control for sampling, batch sizes, feature leakage and dependence within employees/batches, and do not confuse separability with corruption. It is deferred until enough comparable independent batches and meaningful stratified sampling exist.

