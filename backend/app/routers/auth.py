import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.db import get_db
from app.deps import SESSION_COOKIE, get_current_session, get_current_user, require_csrf
from app.models import Session as LoginSession
from app.models import User
from app.schemas.auth import (
    AuthOut,
    GoogleTokenRequest,
    LoginRequest,
    NonceOut,
    RegisterRequest,
)
from app.services import auth as auth_service
from app.services.google import GoogleIdentity, InvalidGoogleToken, verify_google_id_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _start_session(db: DbSession, user: User, response: Response) -> AuthOut:
    token, row = auth_service.create_session(db, user)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return AuthOut(user=user, csrf_token=row.csrf_token)


@router.post("/register", response_model=AuthOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, response: Response, db: DbSession = Depends(get_db)):
    try:
        user = auth_service.register_user(db, body.email, body.password)
    except auth_service.EmailAlreadyRegistered:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    return _start_session(db, user, response)


@router.post("/login", response_model=AuthOut)
def login(body: LoginRequest, response: Response, db: DbSession = Depends(get_db)):
    try:
        user = auth_service.authenticate(db, body.email, body.password)
    except auth_service.InvalidCredentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _start_session(db, user, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_csrf)])
def logout(
    response: Response,
    session: LoginSession = Depends(get_current_session),
    db: DbSession = Depends(get_db),
):
    auth_service.delete_session(db, session)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=AuthOut)
def me(
    user: User = Depends(get_current_user),
    session: LoginSession = Depends(get_current_session),
):
    return AuthOut(user=user, csrf_token=session.csrf_token)


# ---- Google Sign-In -------------------------------------------------------------------

NONCE_COOKIE = "g_nonce"
NONCE_PATH = "/api/auth/google"  # cookie is only sent to the Google endpoints
GoogleVerifier = Callable[[str, str | None], GoogleIdentity]


def get_google_verifier() -> GoogleVerifier:
    """Dependency so tests can replace the real Google verification."""
    return verify_google_id_token


def _clear_nonce_headers() -> dict[str, str]:
    """Set-Cookie header that deletes the nonce; usable on error responses too."""
    tmp = Response()
    tmp.delete_cookie(NONCE_COOKIE, path=NONCE_PATH)
    return {"set-cookie": tmp.headers["set-cookie"]}


@contextmanager
def _google_errors() -> Iterator[None]:
    """Translate service errors to HTTP. The nonce is single-use: cleared even on failure."""
    headers = _clear_nonce_headers()
    try:
        yield
    except InvalidGoogleToken:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google token", headers=headers)
    except auth_service.GoogleEmailNotVerified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Google email is not verified", headers=headers)
    except auth_service.GoogleAccountConflict:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An account with this email already exists. Log in with your password, "
            "then link Google from your account.",
            headers=headers,
        )
    except auth_service.GoogleIdentityConflict:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This Google account is already linked, or you already linked another one.",
            headers=headers,
        )


@router.post("/google/nonce", response_model=NonceOut)
def google_nonce(response: Response):
    """Issue a nonce: returned to the page (to give to Google) and kept in an HttpOnly cookie.

    The ID token comes back with this nonce inside it; the backend only accepts it if it
    equals the cookie, so a token obtained elsewhere can't be used in this browser.
    """
    nonce = secrets.token_urlsafe(32)
    response.set_cookie(
        NONCE_COOKIE,
        nonce,
        max_age=300,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=NONCE_PATH,
    )
    return NonceOut(nonce=nonce)


@router.post("/google", response_model=AuthOut)
def google_login(
    body: GoogleTokenRequest,
    request: Request,
    response: Response,
    db: DbSession = Depends(get_db),
    verifier: GoogleVerifier = Depends(get_google_verifier),
):
    with _google_errors():
        identity = verifier(body.id_token, request.cookies.get(NONCE_COOKIE))
        user = auth_service.login_or_register_with_google(db, identity)
    out = _start_session(db, user, response)
    response.delete_cookie(NONCE_COOKIE, path=NONCE_PATH)
    return out


@router.post("/google/link", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_csrf)])
def google_link(
    body: GoogleTokenRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    verifier: GoogleVerifier = Depends(get_google_verifier),
):
    with _google_errors():
        identity = verifier(body.id_token, request.cookies.get(NONCE_COOKIE))
        auth_service.link_google_identity(db, user, identity)
    response.delete_cookie(NONCE_COOKIE, path=NONCE_PATH)
