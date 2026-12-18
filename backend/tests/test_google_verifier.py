"""Tests the real verify_google_id_token, with only google-auth's network call replaced."""

import pytest

from app.config import settings
from app.services import google as google_service
from app.services.google import InvalidGoogleToken, verify_google_id_token

CLIENT_ID = "test-client-id.apps.googleusercontent.com"


@pytest.fixture
def claims(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", CLIENT_ID)
    data = {
        "iss": "https://accounts.google.com",
        "sub": "g-1",
        "email": "a@gmail.com",
        "email_verified": True,
        "nonce": "n-123",
    }
    calls = []

    def fake_verify(token, transport, audience):
        calls.append((token, audience))
        return data

    monkeypatch.setattr(google_service.id_token, "verify_oauth2_token", fake_verify)
    data["_calls"] = calls
    return data


def test_valid_token_returns_identity_and_checks_our_audience(claims):
    identity = verify_google_id_token("tok", "n-123")
    assert (identity.sub, identity.email, identity.email_verified) == ("g-1", "a@gmail.com", True)
    assert claims["_calls"] == [("tok", CLIENT_ID)]


def test_email_verified_must_be_exactly_true(claims):
    claims["email_verified"] = "true"  # a string is not the boolean True
    assert verify_google_id_token("tok", "n-123").email_verified is False
    del claims["email_verified"]
    assert verify_google_id_token("tok", "n-123").email_verified is False


def test_library_failure_becomes_invalid_token(monkeypatch, claims):
    def boom(*a, **k):
        raise ValueError("Token expired")

    monkeypatch.setattr(google_service.id_token, "verify_oauth2_token", boom)
    with pytest.raises(InvalidGoogleToken):
        verify_google_id_token("tok", "n-123")


def test_wrong_issuer_is_rejected(claims):
    claims["iss"] = "https://evil.example"
    with pytest.raises(InvalidGoogleToken):
        verify_google_id_token("tok", "n-123")


@pytest.mark.parametrize("expected", [None, "", "other-nonce"])
def test_nonce_must_match_the_one_we_issued(claims, expected):
    with pytest.raises(InvalidGoogleToken):
        verify_google_id_token("tok", expected)


def test_token_without_nonce_claim_is_rejected(claims):
    del claims["nonce"]
    with pytest.raises(InvalidGoogleToken):
        verify_google_id_token("tok", "n-123")


def test_unconfigured_client_id_refuses_everything(claims, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    with pytest.raises(InvalidGoogleToken):
        verify_google_id_token("tok", "n-123")


@pytest.mark.parametrize("missing", ["sub", "email"])
def test_token_without_subject_or_email_is_rejected(claims, missing):
    del claims[missing]
    with pytest.raises(InvalidGoogleToken):
        verify_google_id_token("tok", "n-123")
