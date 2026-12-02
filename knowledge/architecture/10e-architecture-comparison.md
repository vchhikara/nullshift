# NullShift | Source section 10.5

### 10.5 Comparative decision

| Dimension | A: existing IGA hybrid | B: distributed OSS | C: minimal custom gate |
|---|---|---|---|
| Reuses identity semantics | High when IGA already licensed | Medium with midPoint; mock initially | Mock/stock IGA adapter only |
| Adaptive HR model | Custom | Custom | Custom |
| Admission/review | Custom gateway plus native safeguards | Custom service + durable workflow | Custom DB-backed workflow |
| External integration risk | High, real IGA semantics/quotas | High, multiple components | Lowest initial surface; real target still requires tests |
| Operational burden | Medium plus inherited IGA | High | Low-medium initially |
| Throughput potential | Source/target limited; scalable workers | Partitioned high sustained compute; gate bottleneck | Vectorized single-node/DB first; scale after measurement |
| Private/no spend | Only if existing authorized entitlement | Yes for OSS components, local capacity permitting | Yes; strongest starting fit |
| Implementation complexity | Moderate-high | High | Moderate prototype/high production |
| When to select | Customer has IGA and permits sandbox integration | Workload/availability demonstrates need | Independent developer building verifiable system |

