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
from app.models import AuthIdentity, User
from app.models import Session as LoginSession
from app.services.google import GoogleIdentity

_hasher = PasswordHasher()  # argon2id with library defaults
# Verified against when the user does not exist, so timing doesn't reveal valid emails.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    pass


class GoogleEmailNotVerified(Exception):
    pass


class GoogleAccountConflict(Exception):
    """A MyHealth account with this email exists: the user must log in and link Google."""


class GoogleIdentityConflict(Exception):
    """The Google account is already linked elsewhere, or the user already has one."""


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


def _find_google_identity(db: DbSession, sub: str) -> AuthIdentity | None:
    return db.scalar(
        select(AuthIdentity).where(
            AuthIdentity.provider == "google", AuthIdentity.provider_subject == sub
        )
    )


def login_or_register_with_google(db: DbSession, identity: GoogleIdentity) -> User:
    """Known Google `sub` -> that user. Otherwise create a new Google-only account.

    A new `sub` whose email already belongs to a MyHealth account is NEVER linked
    automatically (that would allow account takeover); the user must log in and link.
    """
    known = _find_google_identity(db, identity.sub)
    if known:
        user = db.get(User, known.user_id)
        assert user is not None  # FK guarantees it
        return user

    if not identity.email_verified:
        raise GoogleEmailNotVerified
    email = normalize_email(identity.email)
    if db.scalar(select(User).where(User.email == email)):
        raise GoogleAccountConflict

    user = User(email=email, password_hash=None)
    db.add(user)
    try:
        db.flush()  # assigns user.id
        db.add(AuthIdentity(user_id=user.id, provider="google", provider_subject=identity.sub))
        db.commit()
    except IntegrityError:  # concurrent sign-up with the same email or sub
        db.rollback()
        raise GoogleAccountConflict
    return user


def link_google_identity(db: DbSession, user: User, identity: GoogleIdentity) -> None:
    """Attach a Google identity to the logged-in user. Never changes the user's email."""
    if not identity.email_verified:
        raise GoogleEmailNotVerified
    known = _find_google_identity(db, identity.sub)
    if known:
        if known.user_id == user.id:
            return  # already linked: nothing to do
        raise GoogleIdentityConflict
    db.add(AuthIdentity(user_id=user.id, provider="google", provider_subject=identity.sub))
    try:
        db.commit()  # uq_auth_identities_user_provider rejects a second Google account
    except IntegrityError:
        db.rollback()
        raise GoogleIdentityConflict
