# ruff: noqa: F811
"""API-01: the HTTP contract of the review API is written down, and a change to it is a visible change.

The contract file is `docs/api/openapi.json`, made from the code. A test fails when the code and the file
differ. Regenerate after a deliberate change: `PYTHONPATH=tests:tests/sre uv run python tests/sre/test_api_contract.py`.
The error taxonomy is checked here too: every refusal has one of the listed status codes and one body shape.
Scope: the review API (`/api/*` and the pages). The ingestion and delivery steps are Python calls, not HTTP."""
import json
import re
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from test_review_ui import UI, loaded, ui  # noqa: F401  (fixtures)

from nullshift.review.app import create_app
from opfix import stream  # noqa: F401  (fixture)

GOLDEN = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"
TAXONOMY = {200: "ok", 303: "redirect", 400: "bad request", 401: "not signed in", 403: "refused (role, scope, token)",
            404: "unknown", 405: "wrong method", 409: "stale or conflicting decision", 413: "body too large",
            422: "bad parameter", 503: "not ready"}
OPEN = {"/", "/healthz", "/readyz", "/login", "/signed-out", "/auth/callback"}  # answer without a sign-in


def spec() -> dict[str, Any]:
    from test_review_ui import idp
    app = create_app(idp.verifier(), lambda: None, b"pepper")  # type: ignore[arg-type,return-value]
    out: dict[str, Any] = app.openapi()
    out["info"] = {"title": "NullShift review API", "version": "1"}
    return out


def test_the_written_contract_matches_the_code() -> None:
    assert GOLDEN.exists(), "run: PYTHONPATH=tests:tests/sre uv run python tests/sre/test_api_contract.py"
    assert json.loads(GOLDEN.read_text()) == json.loads(json.dumps(spec())), (
        "the API changed. Review the change, then regenerate docs/api/openapi.json")


def test_the_contract_is_well_formed() -> None:
    s = spec()
    assert s["openapi"].startswith("3.")
    ids: list[str] = []
    for path, ops in s["paths"].items():
        assert path.startswith("/"), path
        for method, op in ops.items():
            assert op["responses"], (method, path)
            ids.append(op["operationId"])
    assert len(ids) == len(set(ids)) and len(ids) >= 8
    assert {"/api/batches", "/api/log", "/healthz", "/readyz"} <= set(s["paths"])


def test_every_route_refuses_a_caller_without_sign_in_with_a_listed_code(ui: UI) -> None:
    c = TestClient(ui.client.app, raise_server_exceptions=False, follow_redirects=False)
    sample = {"batch_id": "11111111-1111-1111-1111-111111111111", "action": "approve", "id": "11111111-1111-1111-1111-111111111111"}
    for path, ops in spec()["paths"].items():
        url = re.sub(r"\{(\w+)\}", lambda m: sample.get(m.group(1), "x"), path)
        for method in ops:
            r = c.request(method.upper(), url, content="" if method != "get" else None)
            assert r.status_code in TAXONOMY, (method, path, r.status_code)
            if path not in OPEN:
                assert r.status_code in (401, 403, 405, 422), (method, path, r.status_code)


def test_every_api_refusal_has_the_same_json_shape(ui: UI) -> None:
    h = ui.h("rita", "reviewer")
    tries = [("/api/batches?page=x", h), ("/api/batches?state=zzz", h), ("/api/batches", {}),
             ("/api/batches/not-a-uuid", h), ("/api/batches/11111111-1111-1111-1111-111111111111", h),
             ("/api/log?page=x", h), ("/api/nothing", h)]
    for url, hdr in tries:
        r = ui.client.get(url, headers=hdr)
        assert r.status_code in TAXONOMY and r.status_code != 200, (url, r.status_code)
        body = r.json()
        assert set(body) == {"detail"}, (url, body)


if __name__ == "__main__":
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(spec(), indent=1, sort_keys=True) + "\n")
    sys.stdout.write(f"wrote {GOLDEN}\n")
