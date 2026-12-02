# Technology selection

Design for affordable independent replication on CPU and move to distributed components only on measured need. Version information reflects retrieved public listings and the actual local experiment environment as of research date, not a compatibility certification. Verify patches, licenses, CVEs and transitive dependencies before deployment. No cloud resources provisioned or costs incurred. Components not tested are candidates, not an installed stack.

| Capability | First choice / license family | Alternatives and trade-offs | Upgrade trigger |
|---|---|---|---|
| Backend/API | Python + FastAPI (MIT), Pydantic typed contracts; SQLAlchemy (MIT) or psycopg | Go (BSD-style), Java/Spring (Apache-2.0) strong typed concurrency and ecosystem; adds cross-language complexity | CPU/latency profile or team expertise justifies Go/Java adapter or separate services |
| ML | NumPy (BSD), scikit-learn (BSD-3-Clause), SciPy/statsmodels (BSD-style), CPU | River (BSD-3-Clause) online drift; PyTorch (BSD-style) neural; XGBoost (Apache-2.0) supervised challenger | Verified labeled/sequence data and uplift, never GPU by default |
| Data batch | NumPy/SQL, Polars (MIT) or Arrow/Parquet (Apache-2.0) | pandas (BSD), DuckDB (MIT) local analytics; Spark (Apache-2.0) large distributed jobs | Snapshot scan/feature jobs exceed memory/deadline; partition first |
| Transactional control | PostgreSQL (PostgreSQL License), SQLite (public domain) only local | Managed relational DB reduces ops; document DB harder for cross-table gate invariants | Postgres before multi-user production; shard if measured write contention |
| Time-series | SQL feature rows + partitioned Parquet | TimescaleDB editions/license terms vary; Prometheus (Apache-2.0) operational metrics not source-of-truth | High-volume temporal queries demonstrate storage/query bottleneck |
| Artifacts | Encrypted object store (S3-compatible interface); filesystem local | Cloud-managed versioning/object lock or approved self-hosted store; licensing/retention vary | Multi-worker sharing, durability and immutable retention requirement |
| Queue | PostgreSQL outbox + leased worker; durable idempotency | Kafka (Apache-2.0), RabbitMQ (MPL-2.0), managed queue; add brokers and ops | Multiple downstream consumers, sustained backlog, independent scaling |
| Stream | Defer; Apache Flink (Apache-2.0) for event-time state if needed | Kafka Streams (Apache-2.0), Beam (Apache-2.0), microbatch SQL | Actual CDC source and latency need or windowed processing exceeds batch SLA |
| Identity integration | REST poller, SCIM 2.0 where supported, vendor-specific IGA adapter | Vendor native staging often preferred if enforceable; SDK terms may differ | Connector capability discovery, transactional contract and sandbox tests |
| Workflow | SQL state machine with explicit guards, worker | Temporal server (MIT) or approved BPM/workflow system for durable long-lived orchestration; don't duplicate authority | Complex multi-day workflows/retries cause state machine operational burden |
| Monitoring and experiments | Structured logs, OTel (Apache-2.0), Prometheus; JSON experiment registry local | MLflow (Apache-2.0), secure dashboard (Grafana OSS AGPLv3; check edition), commercial model monitoring | Model fleet, independent promotion, trace correlation and retention |
| AuthN/AuthZ | Existing organization OIDC IdP, workload identity; server policy + SQL role isolation | Keycloak (Apache-2.0), OPA (Apache-2.0) for policy as code; avoid DIY token issuer | Tenant/role complexity, centrally managed policy; verify policy version binding |
| Deployment | Python venv local; OCI containers using Podman/Docker Engine (Apache-2.0 core, Desktop terms differ); managed VM/container | Kubernetes (Apache-2.0) for many independently scaled services; overhead unnecessary for MVP | Measured reliability, replication and team maturity; use managed DB where feasible |
| Tests | unittest/pytest (MIT), Hypothesis (MPL-2.0), JSON Schema validation | Testcontainers (check language implementation license), Locust/k6 (check edition/license), fake SCIM/IGA sink | Production integration and load testing; controlled staging only |

License names are orientation, not legal review; verify each version/edition and dependency notices. Only NumPy, scikit-learn and Python stdlib used directly in the runnable prototype; no external software binaries or vendor code bundled. See LICENCES.md. CPU memory depends on feature cardinality and snapshot size; do not size from the sparse experiment. GPU not required for recommended pilot.

## Version/maintenance evidence

| Component | Observed version / status | Provenance / action |
|---|---|---|
| Python | 3.13.5 actual runtime | evidence results; reproduce this version first, choose security-supported patched interpreter for production |
| NumPy | 2.3.5 actual | direct dependency pin; reproduce, then compatibility/security test updates |
| scikit-learn | 1.8.0 actual; retrieved stable docs identify 1.9.1 | S11; not a claim that prototype tested latest; pin known version, validate current stable before deployment |
| PostgreSQL | official support listing 18.7 and 17.12 supported, 14 EOL Nov 2026 | S22; select supported 18 minor after integration compatibility; recheck patch version at release |
| Flink | 2.3.0 listed latest stable | S28; optional; independently check connector release compatibility and JVM/Python support |
| River | 0.26.1 labeled latest in retrieved release list | S29; optional drift candidate; evaluate online learning and license separately |
| DuckDB | 2.0.1 listed (2026-11-20) | S30; optional offline analytics; not deployed |
| MLflow | 3.18.0 listed latest | S31; optional registry; secure backend and artifact storage, pin immutable model versions (S23) |
| Others | exact stable versions not individually verified in this research pass | consult official release and support pages, lock exact versions/hashes, run CI matrix and vulnerability/license checks; no fabricated version |

## Economic and operational evaluation

Start one development machine, local CLI, no broker, no GPU, no managed SaaS. Production pilot can use one logical codebase, API and isolated worker deployments, durable SQL and object storage, existing IdP and dashboards; use HA according to agreed RPO/RTO. Costs depend on snapshot retention, DB/storage, worker utilization, IGA rate limits and review burden. Model training on small daily feature histories is usually not dominant; verify actual CPU and memory. Benchmark before buying hardware or using Kubernetes. Evaluate compatibility of vendor staging/SCIM version, policy dry-run, version preconditions, idempotency, target readback, quota and API licensing; no assumption of supported vendor integration. For dependencies produce resolved hash-locked requirements, SBOM, license report, CI, CVE scans and signed images. The direct requirements.txt reproduces actual direct versions; it is not a full lockfile. Record transitive environment in evidence.
