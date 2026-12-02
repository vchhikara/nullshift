## 8. Feature Engineering and Anomaly Detection

### 8.1 Detector input and point-in-time contract

The ML engine consumes only the immutable feature artifact of a sealed batch, supported by the pinned prior state, calendar context, contract metadata and eligible history. No fault labels, scenario names, future corrections, later reviewer decisions, post-release outcomes or future category vocabularies enter the scoring path. Each feature definition includes units, grain, eligibility expression, old-state version, time window, missingness semantics, feature code version and history cutoff. Record both feature values and support, including cohort size and reference count. Deterministic invalidity is evaluated even when scoring is unavailable; an integrity failure is not made safe by removing the corresponding feature from ML.

