"""GOV-01 conformance: random action traces on real PostgreSQL match a reference model.

The reference model mirrors formal/ReleaseKernel.tla (approve, reject, supersede, reconcile).
"""
from typing import Any

import hypothesis.strategies as st
from hypothesis import settings
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test

from conftest import World, connect
from nullshift.control.release import Refused, approve, reject, supersede

BASES = [0, 0, 1]  # two batches share a base (write skew), one depends on the first release


def make(db: str) -> type[RuleBasedStateMachine]:
    class Kernel(RuleBasedStateMachine):
        def __init__(self) -> None:
            super().__init__()
            w = World(db)
            self.t = w.tenant()
            self.d = w.domain(self.t)
            self.b = [w.batch(self.t, self.d, base=x) for x in BASES]
            self.w = w
            self.rel = connect("ns_release", db)
            self.rec = connect("ns_reconciler", db)
            self.state = ["held"] * 3
            self.version = [0] * 3
            self.approved = 0
            self.reconciled = 0

        def teardown(self) -> None:
            self.rel.close()
            self.rec.close()
            self.w.admin.close()

        def _try(self, i: int, act: Any, new: str, ok: bool) -> None:
            bid, digest = self.b[i]
            try:
                act(self.rel, self.t, bid, self.version[i], digest, "rev")
                assert ok, "kernel accepted an action the model forbids"
                self.state[i] = new
                self.version[i] += 1
            except Refused:
                assert not ok, "kernel refused an action the model allows"

        @rule(i=st.integers(0, 2))
        def do_approve(self, i: int) -> None:
            ok = (self.state[i] == "held" and self.approved == BASES[i]
                  and self.reconciled == BASES[i])
            self._try(i, lambda c, t, b, v, d, r: approve(c, t, b, v, d, r, self.w.assessment(t, b, d, v)),
                      "approved", ok)
            if ok:
                self.approved += 1

        @rule(i=st.integers(0, 2))
        def do_reject(self, i: int) -> None:
            self._try(i, reject, "rejected", self.state[i] == "held")

        @rule(i=st.integers(0, 2))
        def do_supersede(self, i: int) -> None:
            self._try(i, supersede, "superseded", self.state[i] == "held")

        @rule()
        def do_reconcile(self) -> None:
            # Setup shortcut: the real reconciler is tested in tests/safety (ADR-0011).
            self.w.admin.execute("UPDATE identity_domain SET reconciled_generation = %s"
                                 " WHERE id = %s", (self.approved, self.d))
            self.reconciled = self.approved

        @invariant()
        def database_matches_model(self) -> None:
            rows = self.w.admin.execute(
                "SELECT id, state, version FROM batch WHERE tenant_id = %s", (self.t,)).fetchall()
            got = {r[0]: (r[1], r[2]) for r in rows}
            assert got == {b[0]: (self.state[i], self.version[i]) for i, b in enumerate(self.b)}
            gen = self.w.row("SELECT approved_generation, reconciled_generation FROM"
                             " identity_domain WHERE id = %s", self.d)
            assert gen == (self.approved, self.reconciled)
            decided = sum(s != "held" for s in self.state)
            assert self.w.row("SELECT count(*) FROM decision WHERE tenant_id=%s", self.t) == (decided,)
            assert self.w.row("SELECT count(*) FROM outbox WHERE tenant_id=%s", self.t) == (
                self.approved,)

    return Kernel


def test_kernel_matches_reference_model(db: str) -> None:
    run_state_machine_as_test(
        lambda: make(db)(),
        settings=settings(max_examples=60, stateful_step_count=20, deadline=None),
    )
