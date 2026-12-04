"""SEC-02, SEC-03: the sign-in realm for production has no test shortcut. Only the pure plan is tested
here. The plan was not run against a production-mode Keycloak (see runbooks/deployment.md)."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "setup_realm", Path(__file__).resolve().parents[2] / "deploy" / "oidc" / "setup_realm.py")
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
plan = mod.plan

PROD = {"NS_REALM_PRODUCTION": "1", "NS_REVIEW_PUBLIC_URL": "https://review.example.org",
        "NS_UI_PUBLIC_URL": "https://ui.example.org:8443/"}


def test_development_plan_keeps_the_test_shortcuts() -> None:
    p = plan({})
    assert p["direct_grant"] and p["demo_users"] and not p["production"]
    assert set(p["ui"]) == {"http://127.0.0.1:8400", "http://127.0.0.1:8500"}


def test_production_plan_has_no_password_grant_no_demo_users_and_needs_https() -> None:
    p = plan(PROD)
    assert p["production"] and not p["direct_grant"] and not p["demo_users"]
    assert p["ui"] == {"https://review.example.org": "/auth/callback", "https://ui.example.org:8443": "/callback"}
    assert p["realm"]["sslRequired"] == "all" and p["realm"]["bruteForceProtected"] is True


@pytest.mark.parametrize("bad", ["http://ui.example.org", "https://ui.example.org/app", "https://*.example.org",
                                 "ftp://x", "ui.example.org", "https://ui.example.org?x=1"])
def test_production_plan_refuses_a_bad_redirect_address(bad: str) -> None:
    with pytest.raises(SystemExit, match="refuse"):
        plan({"NS_REALM_PRODUCTION": "1", "NS_UI_PUBLIC_URL": bad})


def test_production_plan_needs_at_least_one_address() -> None:
    with pytest.raises(SystemExit, match="needs"):
        plan({"NS_REALM_PRODUCTION": "1"})


def test_the_lan_address_is_added_only_in_development() -> None:
    assert "http://192.168.1.9:8500" in plan({"NS_LAN_IP": "192.168.1.9"})["ui"]
    assert not any("192.168" in u for u in plan({**PROD, "NS_LAN_IP": "192.168.1.9"})["ui"])
