"""
Verify a kya token targeted to an external seller domain.
Tokens carry sdm (seller domain).
"""
import jwt

from config import (
    EXPECTED_ENV,
    SKYFIRE_ISSUER_BY_ENV,
    JWKS_URL,
    ALGORITHM,
    EXPECTED_TOKEN_TYP,
    EXPECTED_SDM,
)
from utils import get_jwks
from helpers.common import validate_header_claims, validate_common_payload_claims
from helpers.kya import validate_kya_claims


def verifyTokenToExternalSeller(token):
    issuer = SKYFIRE_ISSUER_BY_ENV[EXPECTED_ENV]
    jwks = get_jwks(JWKS_URL)

    try:
        header = jwt.get_unverified_header(token)
        payload = jwt.decode(
            token,
            jwks[header.get("kid")],
            algorithms=[ALGORITHM],
            issuer=issuer,
            options={"verify_aud": False},
        )
    except (jwt.PyJWTError, KeyError) as err:
        print("JWT verification failed:", err)
        return {"success": False, "error": "invalid_token", "message": "JWT verification failed: invalid token."}

    if error := validate_header_claims(header, EXPECTED_TOKEN_TYP):
        return error

    if error := validate_common_payload_claims(payload, EXPECTED_ENV):
        return error

    # sdm matches expected seller domain
    if payload.get("sdm") != EXPECTED_SDM:
        print("Invalid sdm:", payload.get("sdm"))
        return {"success": False, "error": "invalid_sdm", "message": f"sdm must match expected seller domain ({EXPECTED_SDM})."}

    if error := validate_kya_claims(payload):
        return error

    return {"success": True, "header": header, "payload": payload}
