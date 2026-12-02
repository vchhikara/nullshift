### 8.3 Conditional count models

**Initial champion candidate:** fit a transparent conditional reference for bounded distinct changes using a binomial model when residual dispersion supports it; otherwise beta-binomial or a hierarchical overdispersed predictive model. Keep robust residuals as an independently calibrated baseline; selection is empirical. Model count, rate and uncertainty together.

For `Y_k` distinct changed people among `n_k` eligible in a comparable batch:

\[
Y_k\mid n_k,p_k\sim\mathrm{Binomial}(n_k,p_k),\qquad
\mathrm{logit}(p_k)=\beta_0+\beta^T z_k+u_{c(k)}.
\]

`z_k` is a small fixed contextual vector (weekday, known calendar events, duration class, mapping regime); `u_c` is a partially pooled cohort intercept. Conditional independence of identities is often false because HR campaigns induce correlation. With `p_k` randomly varying between comparable days, a beta-binomial model `p_k ~ Beta(α,β)` yields

\[
\mu=n\frac{\alpha}{\alpha+\beta},\quad
\operatorname{Var}(Y)=n\bar p(1-\bar p)\left[1+(n-1)\rho\right],\quad
\rho=\frac{1}{\alpha+\beta+1}.
\]

The overdispersion factor prevents naively shrinking prediction intervals as employee count increases when entire batches move together. A beta-binomial exchangeable mixture is still a simplification; estimate conditional predictive distributions and assess residuals prospectively. For a small cohort, pool toward its parent/reference with shrinkage rather than fit unrestricted coefficients from a few events. A pragmatic smoothed estimate is `(Y_hist + κ p_parent)/(N_hist + κ)`, with `κ` fit on training/development, exposure and regime alignment; do not interpret repeated employee-days as independent without checking. A fuller hierarchical logistic/beta-binomial model can estimate between-cohort variability when sufficient data support it.

For repeated transition/event counts `C_k` with exposure `L_k`, a negative-binomial model with log link and offset is appropriate when events are unbounded and overdispersed:

\[
C_k\sim\mathrm{NegBin}(\mu_k,\phi),\quad
\log\mu_k=\log L_k+\beta^T z_k+u_c,\quad
\operatorname{Var}(C_k)=\mu_k+\phi\mu_k^2.
\]

For equal duration/coverage, `L_k` can be eligible employees; for irregular duration use employee-time and source generation semantics. A count model fitted to 24-hour exposure is not valid for a missing 7-day batch replayed as a daily one. Rate-based point predictions alone are insufficient: report predicted interval, observed count, expected count, residual direction, denominator and fit support. Use upper and lower predictive tail statistics (discrete/ties conservative); calibrate the actual tails empirically when assumptions are violated. A model fit failure or wide/unsupported prediction interval is uncertainty, not a pass.

Use robust median/MAD for numeric summaries with context-matched history:

\[
m_j=\operatorname{median}(x_{1j},\dots,x_{hj}),\quad
s_j=1.4826\operatorname{median}|x_{ij}-m_j|,\quad
z_j=\frac{x_j-m_j}{\max(s_j,\epsilon_j)}.
\]

The 1.4826 multiplier is a normal-consistency scale convention, not a guarantee of Gaussian residuals. `ε_j` must reflect measurement resolution, count uncertainty or training-derived floor; never choose it to inflate test performance. For a distinct count, one-person rate resolution is `1/n`; for proportions conditional on transitions use the actual event denominator and sampling support. Zero MAD with a genuinely invariant feature may call for deterministic contract handling or exact predictive discrete model, rather than assigning arbitrary huge z-scores. Keep sign for persistent detectors; max absolute standardized residual is a transparent multifeature baseline, jointly calibrated because many features are scanned. Conditional quantiles from comparable verified history are a model-free fallback, but sparse tails and changes of context make them uncertain. Robust methods have finite resistance to contamination; a mostly corrupted reference can still be wrong.

Seasonal forecasting should start with calendar regression, pooled day-of-week effects and residual diagnostics, then compare a simple seasonal baseline or ETS/ARIMA where history actually spans repeat cycles. [Forecasting: Principles and Practice](https://otexts.robjhyndman.com/fpp3/decomposition.html) describes seasonality and decomposition. Do not fit annual seasonality from less than a meaningful number of observed cycles; the existing fixtures' 420 days and shorter training windows are insufficient for reliable annual tenant-specific estimation. For variable source schedule use known generation duration and business calendar. Use regularized/partial pooling, temporal validation and hold unsupported regimes.

