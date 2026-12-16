"""Authentication, Argon2id password hashing, PyJWT tokens, and refresh token rotation."""

import hashlib
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import ActivityLog, RefreshToken, User

_ph = PasswordHasher()  # Argon2id by default in argon2-cffi >= 21.2
_bearer = HTTPBearer(auto_error=False)

# Bounded failed-login tracker: key -> list of failure timestamps
_failed_logins: Dict[str, list[float]] = {}
_login_lock = threading.Lock()
_MAX_LOGIN_ATTEMPTS = 7
_LOGIN_WINDOW_SECONDS = 120


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return _ph.verify(hashed_password, plain_password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        attempts = [t for t in _failed_logins.get(key, []) if now - t < _LOGIN_WINDOW_SECONDS]
        _failed_logins[key] = attempts
        if len(attempts) >= _MAX_LOGIN_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please wait a minute before trying again.",
            )


def record_failed_login(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        attempts = [t for t in _failed_logins.get(key, []) if now - t < _LOGIN_WINDOW_SECONDS]
        attempts.append(now)
        _failed_logins[key] = attempts


def clear_failed_logins(key: str) -> None:
    with _login_lock:
        _failed_logins.pop(key, None)


def create_access_token(user_id: uuid.UUID) -> Tuple[str, int]:
    settings = get_settings()
    if not settings.JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    exp = now + expires_delta
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": uuid.uuid4().hex,
        "token_type": "access",
        "iss": "privacyshield-ai",
        "aud": "privacyshield-api",
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    if not settings.JWT_SECRET_KEY:
        raise HTTPException(status_code=500, detail="JWT configuration missing.")
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer="privacyshield-ai",
            audience="privacyshield-api",
            options={"require": ["sub", "exp", "iat", "jti", "token_type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    if payload.get("token_type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )
    return payload


def issue_refresh_token(
    db: Session,
    user_id: uuid.UUID,
    family_id: Optional[uuid.UUID] = None,
) -> Tuple[str, RefreshToken]:
    settings = get_settings()
    raw_token = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)
    rt = RefreshToken(
        user_id=user_id,
        token_hash=hash_refresh_token(raw_token),
        token_family_id=family_id or uuid.uuid4(),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(rt)
    db.flush()
    return raw_token, rt


def rotate_refresh_token(db: Session, raw_token: str) -> Tuple[User, str, str, int]:
    """Validate, detect reuse, rotate refresh token, and return (user, new_access, new_refresh, expires_in)."""
    token_hash = hash_refresh_token(raw_token)
    rt = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    ).scalar_one_or_none()

    if rt is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh session.")

    now = datetime.now(timezone.utc)
    # Reuse detection: if token was already revoked, revoke entire family
    if rt.revoked_at is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_family_id == rt.token_family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Session family revoked.",
        )

    if rt.expires_at <= now:
        rt.revoked_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")

    user = db.get(User, rt.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive.")

    new_raw, new_rt = issue_refresh_token(db, user.id, family_id=rt.token_family_id)
    rt.revoked_at = now
    rt.last_used_at = now
    rt.replaced_by_token_id = new_rt.id
    db.commit()

    access_token, expires_in = create_access_token(user.id)
    return user, access_token, new_raw, expires_in


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    token_hash = hash_refresh_token(raw_token)
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


def revoke_all_user_tokens(db: Session, user_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()


def record_activity(
    db: Session,
    user_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    status_str: str = "SUCCESS",
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Record a privacy-safe activity log entry (never store PII or secrets in metadata)."""
    log = ActivityLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else None,
        status=status_str,
        metadata_json=metadata or {},
    )
    db.add(log)


def _require_valid_token_sub(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> uuid.UUID:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    payload = decode_access_token(credentials.credentials)
    try:
        return uuid.UUID(payload["sub"])
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.") from exc


def get_current_user(
    user_uuid: uuid.UUID = Depends(_require_valid_token_sub),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_uuid)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )
    return user


def verify_cookie_origin(request: Request) -> None:
    """Strict origin validation for cookie-authenticated endpoints (CSRF defense)."""
    settings = get_settings()
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins_list:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin not permitted for cookie-authenticated request.",
        )
