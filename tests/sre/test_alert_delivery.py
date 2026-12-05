"""D2 offline: the rule file and both configs have the shape Prometheus and Alertmanager need."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT
from nullshift.obs.rules import load_rules


def test_check_mode_reads_rules_and_configs() -> None:
    r = subprocess.run([sys.executable, str(ROOT / "scripts/alert_delivery_test.py"), "--check"],
                       capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["rules"] == 9 and "HoldRateHigh" in out["alerts"] and out["configs"] == "ok"


def test_live_mode_without_binaries_exits_3() -> None:
    r = subprocess.run([sys.executable, str(ROOT / "scripts/alert_delivery_test.py")], capture_output=True,
                       text=True, check=False)
    assert r.returncode == 3 and "binaries" in r.stderr


def test_parser_refuses_a_rule_with_an_unknown_field(tmp_path: Path) -> None:
    bad = (ROOT / "deploy/alerts.yml").read_text().replace("        for: 10m\n", "        for: 10m\n        runbook: x\n", 1)
    (tmp_path / "a.yml").write_text(bad)
    with pytest.raises(ValueError):
        load_rules(tmp_path / "a.yml")


def test_parser_agrees_with_a_real_yaml_parser_when_one_exists() -> None:
    py = "/usr/bin/python3"
    probe = subprocess.run([py or "python3", "-c", "import yaml"], capture_output=True, check=False)
    if probe.returncode:
        pytest.skip("no YAML library on the system python")
    code = ("import yaml,json,sys;d=yaml.safe_load(open(sys.argv[1]));"
            "print(json.dumps([[r['alert'],r['expr'],r['for'],r['annotations']['runbook']]"
            " for g in d['groups'] for r in g['rules']]))")
    for f in ("alerts.yml", "prometheus.yml", "alertmanager.yml"):
        r = subprocess.run([py or "python3", "-c", "import yaml,sys;yaml.safe_load(open(sys.argv[1]))",
                            str(ROOT / "deploy" / f)], capture_output=True, text=True, check=False)
        assert r.returncode == 0, (f, r.stderr)
    r = subprocess.run([py or "python3", "-c", code, str(ROOT / "deploy/alerts.yml")], capture_output=True,
                       text=True, check=True)
    mine = [[x["alert"], x["expr"], x["for"], x["runbook"]] for x in load_rules(ROOT / "deploy/alerts.yml")]
    assert json.loads(r.stdout) == mine
