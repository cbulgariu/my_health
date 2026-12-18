from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session as DbSession

from app.config import settings
from app.db import get_db
from app.deps import SESSION_COOKIE, get_current_session, get_current_user, require_csrf
from app.models import Session as LoginSession
from app.models import User
from app.schemas.auth import AuthOut, LoginRequest, RegisterRequest
from app.services import auth as auth_service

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
