"""SRE-01, SRE-02, SEC-03: redacted JSON logs, bounded metric labels, business gauges on real rows."""
import io
import json
import logging

import pytest

from conftest import World, connect
from nullshift.obs import JsonFormatter, Registry, bind_trace, business_metrics, stage


def logger() -> tuple[logging.Logger, io.StringIO]:
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(JsonFormatter())
    lg = logging.getLogger("obs-test-" + str(id(buf)))
    lg.handlers, lg.propagate = [h], False
    lg.setLevel(logging.INFO)
    return lg, buf


def test_logs_are_json_carry_the_trace_id_and_drop_secrets_and_row_values() -> None:
    lg, buf = logger()
    jwt = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.c2ln"
    with bind_trace("trace-1"):
        lg.info("seal done Bearer abc123def", extra={"fields": {
            "batch": "b1", "rows": [{"id": "e1", "title": "cfo"}], "token": jwt, "title": "cfo",
            "detail": f"dsn postgresql://u:pw@h/db and {jwt}", "count": 5}})
        with stage(lg, "publish", batch="b1"):
            pass
        with pytest.raises(ValueError), stage(lg, "reconcile"):
            raise ValueError("employee e77 has title cfo")
        try:
            raise ValueError("employee e77 has title cfo")
        except ValueError:
            lg.exception("reconcile failed")  # the exception text may hold row values
    text = buf.getvalue()
    lines = [json.loads(x) for x in text.splitlines()]
    assert {x["trace_id"] for x in lines} == {"trace-1"}
    for secret in ("abc123def", jwt, "pw@h", "cfo", "e77", "eyJ"):
        assert secret not in text
    assert lines[0]["count"] == 5 and lines[0]["batch"] == "b1" and lines[0]["token"] == "[redacted]"
    assert [x["status"] for x in lines[1:3]] == ["ok", "error"] and lines[1]["seconds"] >= 0
    assert lines[3]["exc"] == "ValueError" and "e77" not in text  # only the exception type is logged


def test_metric_labels_are_fixed_and_bounded_and_text_is_valid() -> None:
    r = Registry()
    with pytest.raises(ValueError):
        r.inc("bad", "x", ("employee_id",), ("e1",))
    for i in range(250):  # hostile label values cannot create more than the cap of series
        r.inc("stage_total", "Stages", ("stage",), (f"s{i}",))
    r.observe("stage_seconds", "Stage time", 0.3, ("stage",), ("seal",))
    r.set("g", "gauge", 3)
    text = r.render()
    assert text.count("stage_total{") == 101 and 'stage_total{stage="other"} 150.0' in text
    assert 'stage_seconds_bucket{stage="seal",le="0.5"} 1' in text and "stage_seconds_count" in text
    assert "# TYPE g gauge" in text and "\ng 3.0\n" in text
    with pytest.raises(ValueError):
        r.set("g", "gauge", 1, ("a",), ("b",))


def test_business_gauges_read_real_rows_and_a_stale_assessment_shows(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t, approved=3, reconciled=1)
    b, digest = world.batch(t, d, state="held")
    reg = Registry()
    with connect("ns_release", db) as c:
        business_metrics(c, t, reg)
    text = reg.render()
    assert 'nullshift_batches{state="held"} 1.0' in text
    assert "nullshift_unreconciled_generations 2.0" in text
    assert "nullshift_held_without_current_assessment 1.0" in text
    assert "nullshift_operations_uncertain 0.0" in text
    world.assessment(t, b, digest, 0)
    reg2 = Registry()
    with connect("ns_release", db) as c:
        business_metrics(c, t, reg2)
    assert "nullshift_held_without_current_assessment 0.0" in reg2.render()
    assert str(b) not in text and str(t) not in text  # ids are never labels


def test_label_values_are_escaped_in_the_text_output() -> None:
    from nullshift.obs.metrics import Registry
    reg = Registry()
    reg.set("nullshift_probe", "probe", 1.0, ("source",), ('a"b\\c\nd',))
    assert 'nullshift_probe{source="a\\"b\\\\c\\nd"} 1.0' in reg.render()
