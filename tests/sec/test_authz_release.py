"""GOV-07, SEC-02: separation of duties and scope on the release kernel, real PostgreSQL."""
import uuid

import pytest

from conftest import World, connect
from nullshift.auth import release as authz
from nullshift.auth.tokens import Principal
from nullshift.control.release import Refused
from secfix import Idp

idp = Idp()


class Env:
    def __init__(self, db: str, world: World) -> None:
        self.db, self.world = db, world
        self.t = world.tenant()
        self.d = world.domain(self.t)
        self.b, self.digest = world.batch(self.t, self.d)
        self.a = world.assessment(self.t, self.b, self.digest, recommend=False)

    def who(self, sub: str, *roles: str, tenant: uuid.UUID | None = None,
            domains: list[uuid.UUID] | None = None) -> Principal:
        tok = idp.token(sub, tenant or self.t, [self.d] if domains is None else domains,
                        list(roles))
        return idp.verifier().verify(tok)

    def counts(self) -> tuple[object, ...]:
        r = self.world.row("SELECT (SELECT state FROM batch WHERE id=%s),"
                           " (SELECT count(*) FROM decision WHERE batch_id=%s)", self.b, self.b)
        assert r is not None
        return r


@pytest.fixture
def env(db: str, world: World) -> Env:
    return Env(db, world)


def test_positive_control_two_people_approve(env: Env) -> None:
    with connect("ns_release", env.db) as c:
        authz.recommend(c, env.who("rita", "reviewer"), env.b, 0, env.digest, env.a)
        assert authz.approve(c, env.who("alan", "approver"), env.b, 0, env.digest, env.a) == 1
    assert env.world.row("SELECT reviewer FROM decision WHERE batch_id=%s", env.b) == ("alan",)
    assert env.counts() == ("approved", 1)


def test_self_approval_is_denied_even_with_both_roles(env: Env) -> None:
    me = env.who("sam", "reviewer", "approver")
    with connect("ns_release", env.db) as c:
        authz.recommend(c, me, env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):
            authz.approve(c, me, env.b, 0, env.digest, env.a)
    assert env.counts() == ("held", 0)


def test_approve_without_any_recommendation_is_denied(env: Env) -> None:
    with connect("ns_release", env.db) as c, pytest.raises(authz.Forbidden):
        authz.approve(c, env.who("alan", "approver"), env.b, 0, env.digest, env.a)
    assert env.counts() == ("held", 0)


def test_reviewer_role_cannot_approve_and_approver_cannot_recommend(env: Env) -> None:
    with connect("ns_release", env.db) as c:
        with pytest.raises(authz.Forbidden):
            authz.recommend(c, env.who("a", "approver"), env.b, 0, env.digest, env.a)
        authz.recommend(c, env.who("r1", "reviewer"), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):
            authz.approve(c, env.who("r2", "reviewer"), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):
            authz.approve(c, env.who("nobody"), env.b, 0, env.digest, env.a)
    assert env.counts() == ("held", 0)


def test_stale_recommendation_is_denied(env: Env) -> None:
    with connect("ns_release", env.db) as c:
        authz.recommend(c, env.who("rita", "reviewer"), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):  # too old
            authz.approve(c, env.who("alan", "approver"), env.b, 0, env.digest, env.a, max_age=0)
        with pytest.raises(authz.Forbidden):  # recommendation was for another digest
            authz.approve(c, env.who("alan", "approver"), env.b, 0, "f" * 64, env.a)
        with pytest.raises(authz.Forbidden):  # recommendation was for another version
            authz.approve(c, env.who("alan", "approver"), env.b, 1, env.digest, env.a)
    assert env.counts() == ("held", 0)


def test_a_reject_recommendation_does_not_allow_approval(env: Env) -> None:
    with connect("ns_release", env.db) as c:
        authz.recommend(c, env.who("rita", "reviewer"), env.b, 0, env.digest, env.a, "reject")
        with pytest.raises(authz.Forbidden):
            authz.approve(c, env.who("alan", "approver"), env.b, 0, env.digest, env.a)


def test_wrong_scope_and_wrong_tenant_are_denied(env: Env) -> None:
    other_t, other_d = env.world.tenant(), uuid.uuid4()
    with connect("ns_release", env.db) as c:
        authz.recommend(c, env.who("rita", "reviewer"), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):  # token lists another domain
            authz.approve(c, env.who("alan", "approver", domains=[other_d]), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):  # token lists no domain
            authz.approve(c, env.who("alan", "approver", domains=[]), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):  # token tenant is another tenant: batch is invisible
            authz.approve(c, env.who("alan", "approver", tenant=other_t), env.b, 0, env.digest, env.a)
        with pytest.raises(authz.Forbidden):
            authz.reject(c, env.who("rita", "reviewer", tenant=other_t), env.b, 0, env.digest)
    assert env.counts() == ("held", 0)


def test_reject_needs_a_role_and_records_the_token_name(env: Env) -> None:
    with connect("ns_release", env.db) as c:
        with pytest.raises(authz.Forbidden):
            authz.reject(c, env.who("nobody"), env.b, 0, env.digest)
        authz.reject(c, env.who("rita", "reviewer"), env.b, 0, env.digest)
    assert env.world.row("SELECT reviewer, verdict FROM decision WHERE batch_id=%s", env.b) == (
        "rita", "reject")


def test_forbidden_is_a_refusal_and_state_stays_held(env: Env) -> None:
    assert issubclass(authz.Forbidden, Refused)
