# D2 alert delivery (live run, 2026-12-05)

Owner approval for the download came through the coordinating session (message of 2026-12-05). Only the two approved files were fetched.

## Tools
| Tool | Version | File | Bytes | SHA-256 check |
|---|---|---|---|---|
| Prometheus | 3.16.0 (revision e2e28ade) | prometheus-3.16.0.linux-amd64.tar.gz, from github.com/prometheus/prometheus/releases/download/v3.16.0/ | 113,671,675 | `sha256sum -c` against the release `sha256sums.txt`: OK |
| Alertmanager | 0.35.1 (revision cc2a702d) | alertmanager-0.35.1.linux-amd64.tar.gz, from github.com/prometheus/alertmanager/releases/download/v0.35.1/ | 42,637,642 | `sha256sum -c` against the release `sha256sums.txt`: OK |

Each file sits in its own new directory under `~/.local/share/nullshift-tools/` (outside the repository, nothing committed). The archives were extracted only after the check.

## Static checks (promtool 3.16.0, amtool 0.35.1)
- `promtool check rules deploy/alerts.yml`: SUCCESS, 9 rules found.
- `promtool check config deploy/prometheus.yml`: valid.
- `amtool check-config deploy/alertmanager.yml`: valid, 1 receiver.

## Live run
Command (from the repository root, under `flock var/heavy.lock`):

```
uv run python scripts/alert_delivery_test.py --prometheus ~/.local/share/nullshift-tools/prometheus/prometheus --alertmanager ~/.local/share/nullshift-tools/alertmanager/alertmanager --promtool ~/.local/share/nullshift-tools/prometheus/promtool
```

Everything ran on 127.0.0.1 in a temporary folder with the real `deploy/alerts.yml` (`for: 1m`), the real `deploy/alertmanager.yml` (only the webhook port replaced) and a fake exporter that shows `nullshift_operations_uncertain 1`. Result line (the temp folder name is removed afterwards):

```
{"alert_silenced_in_alertmanager": true, "passed": true, "prometheus_alerts": [["DeliveryUncertain", "firing"]], "promtool_rules": "Checking /tmp/ns-alert-toe4h_b3/alerts.yml\n  SUCCESS: 9 rules found", "rule_alert_delivered": true, "silence_active": true, "silence_id_returned": true, "test_alert_delivered": true, "webhook_payloads": [["firing", ["NullShiftTestAlert"]], ["firing", ["DeliveryUncertain"]]], "work": "/tmp/ns-alert-toe4h_b3"}
```

What this shows:
1. Alertmanager accepted a posted test alert (`NullShiftTestAlert`) and delivered it to the local webhook.
2. Prometheus loaded the rules, scraped the exporter, `DeliveryUncertain` went to firing after its 1 minute, Alertmanager delivered it to the same webhook.
3. A silence for `DeliveryUncertain` (created by `alert-delivery-test`, comment "acknowledged by the delivery test") was stored and active, and Alertmanager then listed the alert as suppressed.
Both processes were stopped by the script. After the run no Prometheus or Alertmanager process was left.

## Found on the way
Prometheus 3 dropped the first scrape because the fake exporter sent no `Content-Type`. The exporter now sends `text/plain; version=0.0.4`, as `scripts/metrics_exporter.py` does.

## Limits
- The webhook is a local test receiver. A real page, chat message or acknowledgement by a person is not proven. The silence stands for the acknowledgement record.
- The gauges came from a fake exporter. `scripts/metrics_exporter.py` against the real database was not run with Prometheus.
- One run.
