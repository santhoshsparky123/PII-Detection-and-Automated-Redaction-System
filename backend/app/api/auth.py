"""Authentication API endpoints (register, login, refresh, logout, logout-all, me)."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import User, UserPreference
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserPublic
from app.services.auth_service import (
    check_login_rate_limit,
    clear_failed_logins,
    create_access_token,
    get_current_user,
    hash_password,
    issue_refresh_token,
    record_activity,
    record_failed_login,
    revoke_all_user_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_cookie_origin,
    verify_password,
)
from app.utils.entity_registry import get_default_enabled_categories

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "ps_refresh_token"


def _user_to_public(user: User) -> UserPublic:
    return UserPublic(
        id=str(user.id),
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
    )


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> UserPublic:
    existing = db.execute(
        select(User).where(or_(User.email == payload.email, User.username == payload.username))
    ).scalar_one_or_none()
    if existing:
        if existing.email == payload.email:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        raise HTTPException(status_code=409, detail="This username is already taken.")

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        is_active=True,
    )
    db.add(user)
    db.flush()

    prefs = UserPreference(
        user_id=user.id,
        enabled_pii_categories=get_default_enabled_categories(),
        masking_configuration={"visible_start": 1, "visible_end": 4, "mask_char": "X"},
        preferences={},
    )
    db.add(prefs)
    record_activity(db, user.id, "USER_REGISTERED", "user", str(user.id))
    db.commit()
    db.refresh(user)
    return _user_to_public(user)


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    response.headers["Cache-Control"] = "no-store"
    ident = payload.identifier.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{ident}:{client_ip}"
    check_login_rate_limit(rate_key)

    user = db.execute(
        select(User).where(or_(User.email == ident, User.username == ident))
    ).scalar_one_or_none()

    if not user or not verify_password(payload.password, user.hashed_password):
        record_failed_login(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    clear_failed_logins(rate_key)
    user.last_login_at = datetime.now(timezone.utc)
    raw_refresh, _ = issue_refresh_token(db, user.id)
    access_token, expires_in = create_access_token(user.id)
    record_activity(db, user.id, "USER_LOGGED_IN", "user", str(user.id))
    db.commit()

    _set_refresh_cookie(response, raw_refresh)
    return AuthResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=_user_to_public(user),
    )


@router.post("/refresh", response_model=AuthResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    response.headers["Cache-Control"] = "no-store"
    verify_cookie_origin(request)
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing.")

    user, access_token, new_refresh, expires_in = rotate_refresh_token(db, raw_token)
    _set_refresh_cookie(response, new_refresh)
    return AuthResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=_user_to_public(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    verify_cookie_origin(request)
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_token:
        revoke_refresh_token(db, raw_token)
    _clear_refresh_cookie(response)
    return {"logged_out": True}


@router.post("/logout-all")
def logout_all(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    revoke_all_user_tokens(db, current_user.id)
    _clear_refresh_cookie(response)
    return {"logged_out_all": True}


@router.get("/me", response_model=UserPublic)
def get_me(response: Response, current_user: User = Depends(get_current_user)) -> UserPublic:
    response.headers["Cache-Control"] = "no-store"
    return _user_to_public(current_user)
