"""D2: load deploy/alerts.yml and deliver a test alert to a local webhook.

  uv run python scripts/alert_delivery_test.py --check
      Offline. Reads the rules and both configs, checks their shape and prints one JSON line. Exit 0 when valid.
  uv run python scripts/alert_delivery_test.py --prometheus BIN --alertmanager BIN [--promtool BIN] [--fast]
      Live. BIN are binaries the OWNER downloaded and approved. The script never downloads anything.
      1 promtool check rules (when given). 2 start Alertmanager, post a test alert, wait for the webhook.
      3 start Prometheus with the real rules and a fake exporter that shows an uncertain operation, wait
      until DeliveryUncertain reaches the webhook. 4 record a silence (the acknowledgement) and check that
      Alertmanager holds it and suppresses the alert. --fast rewrites every `for:` to 0s in a TEMP copy.
Everything runs on 127.0.0.1 in a temp folder. Exit 0 only when both deliveries arrived."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from nullshift.obs.rules import load_rules

AM, PROM, HOOK, EXP = 9093, 9091, 9095, 9096


def check() -> dict[str, object]:
    rules = load_rules(ROOT / "deploy" / "alerts.yml")
    for r in rules:
        assert (ROOT / r["runbook"]).is_file(), r
    prom = (ROOT / "deploy/prometheus.yml").read_text()
    am = (ROOT / "deploy/alertmanager.yml").read_text()
    assert "rule_files:\n  - alerts.yml" in prom and "alertmanagers:" in prom and "scrape_configs:" in prom
    assert re.search(r"webhook_configs:\n\s+- url: http://127\.0\.0\.1:\d+/", am)
    return {"rules": len(rules), "alerts": [r["alert"] for r in rules], "configs": "ok"}


class Hook(BaseHTTPRequestHandler):
    got: ClassVar[list[dict[str, object]]] = []

    def do_POST(self) -> None:
        n = int(self.headers.get("Content-Length", "0"))
        Hook.got.append(json.loads(self.rfile.read(n)))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_: object) -> None:
        pass


class Exporter(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = b"nullshift_operations_uncertain 1\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")  # Prometheus 3 refuses a blank type
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        pass


def serve(port: int, h: type[BaseHTTPRequestHandler]) -> HTTPServer:
    s = HTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def wait_alert(name: str, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        for p in Hook.got:
            if any(a.get("labels", {}).get("alertname") == name for a in p.get("alerts", [])):  # type: ignore[attr-defined]
                return True
        time.sleep(1)
    return False


def live(a: argparse.Namespace) -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="ns-alert-"))
    procs: list[subprocess.Popen[bytes]] = []
    out: dict[str, object] = {"work": str(tmp)}
    try:
        rules = (ROOT / "deploy/alerts.yml").read_text()
        if a.fast:
            rules = re.sub(r"for: \d+[smh]", "for: 0s", rules)
        (tmp / "alerts.yml").write_text(rules)
        (tmp / "alertmanager.yml").write_text((ROOT / "deploy/alertmanager.yml").read_text().replace(
            "http://127.0.0.1:9095/alert", f"http://127.0.0.1:{HOOK}/alert"))
        (tmp / "prometheus.yml").write_text((ROOT / "deploy/prometheus.yml").read_text().replace(
            "127.0.0.1:9097", f"127.0.0.1:{EXP}").replace('"127.0.0.1:9093"', f'"127.0.0.1:{AM}"'))
        if a.promtool:
            r = subprocess.run([a.promtool, "check", "rules", str(tmp / "alerts.yml")], capture_output=True,
                               text=True, check=False)
            out["promtool_rules"] = (r.stdout + r.stderr).strip()
            if r.returncode:
                return {**out, "passed": False}
        serve(HOOK, Hook)
        serve(EXP, Exporter)
        procs.append(subprocess.Popen([a.alertmanager, f"--config.file={tmp / 'alertmanager.yml'}",
                                       f"--web.listen-address=127.0.0.1:{AM}", "--cluster.listen-address=",
                                       f"--storage.path={tmp / 'am'}"], stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL))
        time.sleep(3)
        req = urllib.request.Request(f"http://127.0.0.1:{AM}/api/v2/alerts", method="POST",
                                     headers={"Content-Type": "application/json"},
                                     data=json.dumps([{"labels": {"alertname": "NullShiftTestAlert"}}]).encode())
        urllib.request.urlopen(req, timeout=5).read()
        out["test_alert_delivered"] = wait_alert("NullShiftTestAlert", 30)
        procs.append(subprocess.Popen([a.prometheus, f"--config.file={tmp / 'prometheus.yml'}",
                                       f"--web.listen-address=127.0.0.1:{PROM}", f"--storage.tsdb.path={tmp / 'tsdb'}"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        out["rule_alert_delivered"] = wait_alert("DeliveryUncertain", 40 if a.fast else 150)
        al = json.loads(urllib.request.urlopen(
            f"http://127.0.0.1:{PROM}/api/v1/alerts", timeout=5).read())["data"]["alerts"]
        out["prometheus_alerts"] = [(x["labels"]["alertname"], x["state"]) for x in al]
        out["webhook_payloads"] = [(p.get("status"), sorted({x["labels"]["alertname"] for x in p.get("alerts", [])}))
                                   for p in Hook.got]
        sil = urllib.request.Request(f"http://127.0.0.1:{AM}/api/v2/silences", method="POST",
                                     headers={"Content-Type": "application/json"},
                                     data=json.dumps({"matchers": [{"name": "alertname", "value": "DeliveryUncertain",
                                                                    "isRegex": False, "isEqual": True}],
                                                      "startsAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 5)),
                                                      "endsAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 600)),
                                                      "createdBy": "alert-delivery-test",
                                                      "comment": "acknowledged by the delivery test"}).encode())
        out["silence_id_returned"] = bool(json.loads(urllib.request.urlopen(sil, timeout=5).read())["silenceID"])
        time.sleep(2)
        stored = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{AM}/api/v2/silences", timeout=5).read())
        out["silence_active"] = any(x["status"]["state"] == "active" and x["createdBy"] == "alert-delivery-test"
                                    for x in stored)
        alerts = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{AM}/api/v2/alerts", timeout=5).read())
        out["alert_silenced_in_alertmanager"] = any(
            a["labels"]["alertname"] == "DeliveryUncertain" and a["status"]["state"] == "suppressed" for a in alerts)
        out["passed"] = bool(out["test_alert_delivered"] and out["rule_alert_delivered"] and out["silence_active"]
                             and out["alert_silenced_in_alertmanager"])
        return out
    finally:
        for p in procs:
            p.terminate()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--prometheus")
    ap.add_argument("--alertmanager")
    ap.add_argument("--promtool")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args(argv)
    if a.check or not (a.prometheus and a.alertmanager):
        print(json.dumps(check()))
        if not a.check:
            print("live run needs --prometheus and --alertmanager (binaries the owner approved)", file=sys.stderr)
            return 3
        return 0
    res = live(a)
    print(json.dumps(res, sort_keys=True))
    return 0 if res.get("passed") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
