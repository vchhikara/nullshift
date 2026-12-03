"""GOV-01, GOV-02, GOV-05: the release kernel against a small reference model, on real PostgreSQL.

Hypothesis drives random sequences of new batch, approve, reject, supersede, deliver, with right
and wrong versions and digests. After every step the database must equal the model.
A finite run is evidence, not a proof.
"""
import pytest
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    rule,
    run_state_machine_as_test,
)

from conftest import World, connect
from nullshift.control.release import Refused, approve, reject, supersede

WRONG = "f" * 64


class Kernel(RuleBasedStateMachine):
    db = ""

    def __init__(self) -> None:
        super().__init__()
        self.world = World(self.db)
        self.t = self.world.tenant()
        self.d = self.world.domain(self.t)
        self.conn = connect("ns_release", self.db)
        self.batches: list[dict[str, object]] = []
        self.approved = 0
        self.reconciled = 0
        self.decisions = 0

    def teardown(self) -> None:
        self.conn.close()
        self.world.admin.close()

    @initialize()
    def start(self) -> None:
        self.world.champion(self.t)

    @rule(back=st.integers(min_value=0, max_value=2))
    def new_batch(self, back: int) -> None:
        base = max(0, self.approved - back)
        b, digest = self.world.batch(self.t, self.d, base=base)
        self.batches.append({"id": b, "digest": digest, "base": base, "state": "held", "version": 0})

    @rule(data=st.data(), ok_version=st.booleans(), ok_digest=st.booleans())
    def approve_one(self, data: st.DataObject, ok_version: bool, ok_digest: bool) -> None:
        if not self.batches:
            return
        x = data.draw(st.sampled_from(self.batches))
        v = int(x["version"]) + (0 if ok_version else 1)  # type: ignore[call-overload]
        dg = str(x["digest"]) if ok_digest else WRONG
        a = self.world.assessment(self.t, x["id"], dg, v)  # type: ignore[arg-type]
        expect = (x["state"] == "held" and ok_version and ok_digest
                  and x["base"] == self.approved == self.reconciled)
        try:
            gen = approve(self.conn, self.t, x["id"], v, dg, "rev", a)  # type: ignore[arg-type]
        except Refused:
            assert not expect, "the model says approve must succeed"
            return
        assert expect, "the model says approve must be refused"
        assert gen == self.approved + 1
        self.approved += 1
        self.decisions += 1
        x["state"], x["version"] = "approved", int(x["version"]) + 1  # type: ignore[call-overload]

    @rule(data=st.data(), ok_version=st.booleans(), ok_digest=st.booleans(),
          kind=st.sampled_from(["reject", "supersede"]))
    def close_one(self, data: st.DataObject, ok_version: bool, ok_digest: bool, kind: str) -> None:
        if not self.batches:
            return
        x = data.draw(st.sampled_from(self.batches))
        v = int(x["version"]) + (0 if ok_version else 1)  # type: ignore[call-overload]
        dg = str(x["digest"]) if ok_digest else WRONG
        expect = x["state"] == "held" and ok_version and ok_digest
        fn = reject if kind == "reject" else supersede
        try:
            fn(self.conn, self.t, x["id"], v, dg, "rev")  # type: ignore[arg-type]
        except Refused:
            assert not expect
            return
        assert expect
        self.decisions += 1
        x["state"] = "rejected" if kind == "reject" else "superseded"
        x["version"] = int(x["version"]) + 1  # type: ignore[call-overload]

    @rule()
    def deliver(self) -> None:
        self.world.admin.execute("UPDATE identity_domain SET reconciled_generation = approved_generation"
                                 " WHERE id = %s", (self.d,))
        self.reconciled = self.approved

    @invariant()
    def database_equals_model(self) -> None:
        w = self.world
        assert w.row("SELECT approved_generation, reconciled_generation FROM identity_domain"
                     " WHERE id=%s", self.d) == (self.approved, self.reconciled)
        assert w.row("SELECT count(*), count(DISTINCT release_generation) FROM outbox WHERE tenant_id=%s",
                     self.t) == (self.approved, self.approved)
        assert w.row("SELECT count(*) FROM decision WHERE tenant_id=%s", self.t) == (self.decisions,)
        assert w.row("SELECT count(*) FROM (SELECT batch_id FROM decision WHERE tenant_id=%s"
                     " GROUP BY batch_id HAVING count(*) > 1) q", self.t) == (0,)
        for x in self.batches:
            assert w.row("SELECT state, version FROM batch WHERE id=%s", x["id"]) == (x["state"], x["version"])


@pytest.mark.parametrize("seed_note", ["random sequences of kernel calls"])
def test_kernel_matches_reference_model(db: str, seed_note: str) -> None:
    Kernel.db = db
    run_state_machine_as_test(Kernel, settings=settings(
        max_examples=80, stateful_step_count=25, deadline=None, derandomize=False,
        suppress_health_check=list(HealthCheck)))
