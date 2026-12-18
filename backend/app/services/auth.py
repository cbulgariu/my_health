"""Authentication business logic. No FastAPI imports here: routers translate errors to HTTP."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.models import Session as LoginSession
from app.models import User

_hasher = PasswordHasher()  # argon2id with library defaults
# Verified against when the user does not exist, so timing doesn't reveal valid emails.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def register_user(db: DbSession, email: str, password: str) -> User:
    email = normalize_email(email)
    if db.scalar(select(User).where(User.email == email)):
        raise EmailAlreadyRegistered
    user = User(email=email, password_hash=_hasher.hash(password))
    db.add(user)
    try:
        db.commit()  # the unique index also catches a concurrent duplicate
    except IntegrityError:
        db.rollback()
        raise EmailAlreadyRegistered
    return user


def authenticate(db: DbSession, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    # Google-only users have no password hash: they can't log in with a password.
    stored_hash = user.password_hash if user and user.password_hash else _DUMMY_HASH
    try:
        _hasher.verify(stored_hash, password)
    except VerifyMismatchError:
        raise InvalidCredentials
    if not user or not user.password_hash:
        raise InvalidCredentials
    return user


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: DbSession, user: User) -> tuple[str, LoginSession]:
    """Returns (raw cookie token, session row). Only the token's hash is stored."""
    token = secrets.token_urlsafe(32)
    row = LoginSession(
        user_id=user.id,
        token_hash=_hash_token(token),
        csrf_token=secrets.token_urlsafe(32),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.session_days),
    )
    db.add(row)
    db.commit()
    return token, row


def get_valid_session(db: DbSession, token: str) -> LoginSession | None:
    row = db.scalar(select(LoginSession).where(LoginSession.token_hash == _hash_token(token)))
    if row is None:
        return None
    if row.expires_at <= datetime.now(timezone.utc):
        delete_session(db, row)
        return None
    return row


def delete_session(db: DbSession, row: LoginSession) -> None:
    db.delete(row)
    db.commit()


def get_user(db: DbSession, user_id) -> User | None:
    return db.get(User, user_id)
