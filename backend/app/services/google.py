"""Google ID-token verification. The only module that talks to google-auth."""

import hmac
from dataclasses import dataclass

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from app.config import settings

_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
_transport = google_requests.Request()  # fetches (and reuses) Google's signing certificates


class InvalidGoogleToken(Exception):
    pass


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str  # Google's stable, unique user id: the identity key we store
    email: str
    email_verified: bool


def verify_google_id_token(token: str, expected_nonce: str | None) -> GoogleIdentity:
    """Validate an ID token end to end and return the identity it proves.

    Checks signature (Google certs), audience (our client ID), expiry and issuer, then
    that the token's `nonce` claim equals the nonce we issued to this browser. Nothing
    supplied separately by the frontend is trusted.
    """
    if not settings.google_client_id:
        raise InvalidGoogleToken("Google sign-in is not configured")
    if not expected_nonce:
        raise InvalidGoogleToken("Missing nonce")

    try:
        claims = id_token.verify_oauth2_token(token, _transport, settings.google_client_id)
    except ValueError as exc:  # bad signature, wrong audience, expired, malformed...
        raise InvalidGoogleToken(str(exc)) from exc

    if claims.get("iss") not in _GOOGLE_ISSUERS:
        raise InvalidGoogleToken("Wrong issuer")

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(token_nonce, expected_nonce):
        raise InvalidGoogleToken("Nonce mismatch")

    sub, email = claims.get("sub"), claims.get("email")
    if not sub or not email:
        raise InvalidGoogleToken("Token has no subject or email")

    return GoogleIdentity(sub=sub, email=email, email_verified=claims.get("email_verified") is True)
