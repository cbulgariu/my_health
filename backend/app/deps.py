"""FastAPI dependencies: current user, CSRF and Origin checks."""

import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.db import get_db
from app.models import Session as LoginSession
from app.models import User
from app.services import auth as auth_service

SESSION_COOKIE = "session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def check_origin(request: Request) -> None:
    """Applied to the whole app: browsers always send Origin on cross-site writes.

    Requests without an Origin header (curl, server-side tools) pass; those can't be
    driven by a victim's browser, and authenticated routes also need the CSRF token.
    """
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.allowed_origin_list:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Origin not allowed")


def get_current_session(request: Request, db: DbSession = Depends(get_db)) -> LoginSession:
    token = request.cookies.get(SESSION_COOKIE)
    row = auth_service.get_valid_session(db, token) if token else None
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return row


def get_current_user(
    session: LoginSession = Depends(get_current_session), db: DbSession = Depends(get_db)
) -> User:
    user = auth_service.get_user(db, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require_csrf(
    request: Request, session: LoginSession = Depends(get_current_session)
) -> None:
    """Add to any authenticated router/endpoint. Only checks state-changing methods."""
    if request.method in SAFE_METHODS:
        return
    sent = request.headers.get("x-csrf-token", "")
    if not secrets.compare_digest(sent, session.csrf_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid CSRF token")
