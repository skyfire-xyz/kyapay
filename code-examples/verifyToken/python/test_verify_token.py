"""Tests for the token verification examples."""
import json
import sys
import time
import types
import uuid

import jwt
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import ec

ISSUER = "https://issuer.example"
CONFIG = {
    "EXPECTED_ENV": "sandbox",
    "SKYFIRE_ISSUER_BY_ENV": {"sandbox": ISSUER},
    "JWKS_URL": f"{ISSUER}/.well-known/jwks.json",
    "ALGORITHM": "ES256",
    "EXPECTED_TOKEN_TYP": "kya-pay+jwt",
    "EXPECTED_AUDIENCE": "seller-agent",
    "EXPECTED_SDM": "seller.example",
    "EXPECTED_SSI": "seller-service",
    "EXPECTED_STP": "coin",
    "EXPECTED_SPS": "pay_per_use",
    "EXPECTED_SPR": "0.01",
}

config = types.ModuleType("config")
vars(config).update(CONFIG)
sys.modules["config"] = config

from verifyKyaPayTokenToOnboardedService import verifyTokenToOnboardedService  # noqa: E402
from verifyKyaTokenToExternalSeller import verifyTokenToExternalSeller  # noqa: E402

KEY_ID = "key-1"
SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())
PUBLIC_JWK = jwt.algorithms.ECAlgorithm.to_jwk(SIGNING_KEY.public_key(), as_dict=True)
JWKS = {"keys": [{**PUBLIC_JWK, "alg": "ES256", "use": "sig", "kid": KEY_ID}]}


def make_claims(**overrides):
    now = int(time.time())
    return {
        "iss": ISSUER,
        "aud": "some-other-seller",
        "env": "sandbox",
        "iat": now - 10,
        "exp": now + 300,
        "jti": str(uuid.uuid4()),
        "sdm": "seller.example",
        "ssi": "seller-service",
        "hid": {"email": "buyer@example.com"},
        "val": "10000",
        "amt": "0.01",
        "cur": "USD",
        "stp": "coin",
        "sti": {"verified": True},
        "sps": "pay_per_use",
        "spr": "0.01",
        **overrides,
    }


def sign(claims, key=SIGNING_KEY, algorithm="ES256", kid=KEY_ID):
    return jwt.encode(claims, key, algorithm=algorithm, headers={"typ": "kya-pay+jwt", "kid": kid})


def stub_jwks_response(monkeypatch, status_code, body):
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps(body).encode()
    monkeypatch.setattr(requests, "get", lambda *_, **__: response)


@pytest.fixture(autouse=True)
def jwks(monkeypatch):
    stub_jwks_response(monkeypatch, 200, JWKS)


@pytest.fixture(params=[verifyTokenToOnboardedService, verifyTokenToExternalSeller])
def verify(request):
    return request.param


def test_accepts_a_valid_token(verify):
    claims = make_claims()

    result = verify(sign(claims))

    assert result["success"]
    assert result["payload"] == claims
    assert result["header"]["kid"] == KEY_ID


REJECTED = {
    "bad signature": lambda: sign(make_claims(), key=OTHER_KEY),
    "wrong issuer": lambda: sign(make_claims(iss="https://other.example")),
    "expired": lambda: sign(make_claims(exp=int(time.time()) - 60)),
    "wrong algorithm": lambda: sign(make_claims(), key="a" * 32, algorithm="HS256"),
    "unknown key ID": lambda: sign(make_claims(), kid="key-2"),
}


@pytest.mark.parametrize("make_token", REJECTED.values(), ids=REJECTED.keys())
def test_rejects_an_invalid_token(verify, make_token):
    result = verify(make_token())

    assert result["error"] == "invalid_token"


def test_raises_when_the_key_download_fails(verify, monkeypatch):
    stub_jwks_response(monkeypatch, 503, {})

    with pytest.raises(requests.HTTPError):
        verify(sign(make_claims()))


def test_raises_when_the_environment_has_no_issuer(verify, monkeypatch):
    monkeypatch.delitem(config.SKYFIRE_ISSUER_BY_ENV, "sandbox")

    with pytest.raises(KeyError):
        verify(sign(make_claims()))
