# Telemetry and secrets (SRE-01, SEC-03)

- Logs: JSON lines through `nullshift.obs.JsonFormatter`. Fields: `ts`, `level`, `logger`, `msg`, `trace_id`, plus stage fields. One `trace_id` covers one batch lifecycle (`bind_trace`).
- The formatter removes values of keys such as token, secret, password, rows, title, department, manager and employee. It also removes bearer tokens, JWTs and database URLs from text.
- Message text (`msg`) is scrubbed only for secrets (bearer tokens, JWTs, database URLs). Callers keep row values and employee ids out of `msg`. An exception logs its type name only.
- Metrics: `Registry.render()` returns Prometheus text. Label names `id`, `employee_id`, `batch_id`, `user` and `subject` are refused. A metric keeps at most 100 label values.
- Secrets live in `var/secrets/` with mode 0600 and in no log, artifact or commit. Run `detect-secrets` before a commit that adds config.
