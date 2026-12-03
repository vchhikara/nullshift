"""SEC-02: token checks. Wrong issuer, audience, signature, algorithm and expiry are refused."""
import base64
import hmac
import time
import uuid

import pytest
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from nullshift.auth.tokens import Unauthenticated
from secfix import AUD, ISS, Idp, b64

T, D = uuid.uuid4(), uuid.uuid4()
idp = Idp()


def good(**over: object) -> str:
    return idp.token("alice", T, [D], ["reviewer"], **over)


def test_positive_control_claims_become_the_principal() -> None:
    p = idp.verifier().verify(good())
    assert (p.subject, p.name, p.tenant, p.domains, p.roles) == (
        "alice", "alice", T, frozenset({D}), frozenset({"reviewer"}))


def test_unknown_roles_are_dropped() -> None:
    p = idp.verifier().verify(idp.token("x", T, [D], ["reviewer", "offline_access", "admin"]))
    assert p.roles == frozenset({"reviewer"})


@pytest.mark.parametrize("over", [
    {"iss": "https://evil.test"}, {"aud": "other-api"}, {"exp": int(time.time()) - 60},
    {"tenant": None}, {"tenant": "not-a-uuid"}, {"sub": None}, {"exp": None},
])
def test_bad_claims_are_refused(over: dict[str, object]) -> None:
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(good(**over))


def test_token_from_another_key_is_refused() -> None:
    other = Idp(kid="k1")  # same kid, different key
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(other.token("alice", T, [D], ["approver"]))


def test_unknown_kid_is_refused() -> None:
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(Idp(kid="zz").token("alice", T, [D], ["approver"]))


def test_algorithm_none_and_hs256_confusion_are_refused() -> None:
    claims = {"iss": ISS, "aud": AUD, "sub": "m", "iat": 1, "exp": int(time.time()) + 300,
              "tenant": str(T), "realm_access": {"roles": ["approver"]}}
    unsigned = f"{b64({'alg': 'none', 'kid': 'k1'})}.{b64(claims)}."
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(unsigned)
    pub = idp.key.public_key().public_bytes(  # the public key used as an HMAC secret
        Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    head = b64({"alg": "HS256", "kid": "k1"})
    signing = f"{head}.{b64(claims)}"
    sig = base64.urlsafe_b64encode(hmac.new(pub, signing.encode(), "sha256").digest())
    forged = f"{signing}.{sig.rstrip(b'=').decode()}"
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(forged)


def test_tampered_payload_is_refused() -> None:
    h, _, s = good().split(".")
    body = b64({"iss": ISS, "aud": AUD, "sub": "alice", "iat": 1, "exp": int(time.time()) + 300,
                "tenant": str(uuid.uuid4()), "realm_access": {"roles": ["approver"]}})
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(f"{h}.{body}.{s}")


@pytest.mark.parametrize("junk", ["", "abc", "a.b.c", "Bearer x"])
def test_garbage_is_refused(junk: str) -> None:
    with pytest.raises(Unauthenticated):
        idp.verifier().verify(junk)
