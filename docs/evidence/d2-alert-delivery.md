# D2 alert delivery (template, live run pending)

Status on 2026-12-05: NOT RUN LIVE. The owner has not approved the download of Prometheus and Alertmanager. Nothing was downloaded.

Built and checked without the binaries:
- `deploy/prometheus.yml`, `deploy/alertmanager.yml`, `deploy/alerts.yml` (rules use `annotations.runbook`, the form Prometheus accepts).
- `scripts/alert_delivery_test.py --check` reads the rules and both configs. Test: `tests/sre/test_alert_delivery.py`.
- `scripts/metrics_exporter.py` serves the gauges of one tenant for Prometheus to scrape.

Live run (after approval), from the repository root:

```bash
uv run python scripts/alert_delivery_test.py --prometheus <path>/prometheus --alertmanager <path>/alertmanager --promtool <path>/promtool
```

Fill in after the run: tool versions and SHA-256 of the binaries, the command, the JSON result line, the time from rule to webhook, and the webhook payload with the alert name `DeliveryUncertain`. Acknowledgement and paging are not proven by this run. They belong to the real receiver.
