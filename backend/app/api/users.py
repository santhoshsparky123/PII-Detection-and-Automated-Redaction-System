"""User profile and persistent preferences endpoints."""

import re
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import Analysis, Document, RedactedFile, User, UserPreference
from app.schemas.users import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    ProfileUpdateRequest,
    UserPreferenceResponse,
    UserPreferenceUpdateRequest,
    UserProfileResponse,
)
from app.services.auth_service import (
    get_current_user,
    hash_password,
    record_activity,
    revoke_all_user_tokens,
    verify_password,
)
from app.utils.entity_registry import get_default_enabled_categories

router = APIRouter(prefix="/api/users", tags=["Users & Preferences"])


def _get_or_create_prefs(db: Session, user: User) -> UserPreference:
    prefs = db.execute(
        select(UserPreference).where(UserPreference.user_id == user.id)
    ).scalar_one_or_none()
    if prefs is None:
        prefs = UserPreference(
            user_id=user.id,
            enabled_pii_categories=get_default_enabled_categories(),
            masking_configuration={"visible_start": 1, "visible_end": 4, "mask_char": "X"},
            preferences={},
        )
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def _prefs_to_response(p: UserPreference) -> UserPreferenceResponse:
    return UserPreferenceResponse(
        theme=p.theme,
        default_detection_mode=p.default_detection_mode,
        ai_confidence_threshold=p.ai_confidence_threshold,
        default_redaction_method=p.default_redaction_method,
        enabled_pii_categories=p.enabled_pii_categories,
        masking_configuration=p.masking_configuration,
        default_privacy_preset=p.default_privacy_preset,
        default_export_format=p.default_export_format,
        original_file_retention_days=p.original_file_retention_days,
        output_file_retention_days=p.output_file_retention_days,
        auto_delete_originals=p.auto_delete_originals,
        preferences=p.preferences,
    )


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    response.headers["Cache-Control"] = "no-store"
    settings = get_settings()
    doc_stats = db.execute(
        select(func.count(Document.id), func.coalesce(func.sum(Document.file_size), 0))
        .where(Document.user_id == current_user.id)
    ).one()
    red_bytes = db.execute(
        select(func.coalesce(func.sum(RedactedFile.file_size), 0))
        .where(RedactedFile.user_id == current_user.id)
    ).scalar_one()
    analyses_count = db.execute(
        select(func.count(Analysis.id)).where(Analysis.user_id == current_user.id)
    ).scalar_one()

    return UserProfileResponse(
        id=str(current_user.id),
        username=current_user.username,
        email=current_user.email,
        full_name=current_user.full_name,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
        last_login_at=current_user.last_login_at,
        total_documents=int(doc_stats[0] or 0),
        total_analyses=int(analyses_count or 0),
        storage_used_bytes=int(doc_stats[1] or 0) + int(red_bytes or 0),
        storage_limit_bytes=settings.max_user_storage_bytes,
    )


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()

    if payload.username is not None:
        uname = payload.username.strip().lower()
        if not re.match(r"^[a-z0-9_.-]{3,50}$", uname):
            raise HTTPException(status_code=400, detail="Invalid username format.")
        dup = db.execute(
            select(User).where(User.username == uname, User.id != current_user.id)
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(status_code=409, detail="Username is already taken.")
        current_user.username = uname

    if payload.email is not None:
        new_email = str(payload.email).strip().lower()
        if new_email != current_user.email:
            if not payload.current_password or not verify_password(payload.current_password, current_user.hashed_password):
                raise HTTPException(status_code=401, detail="Current password is required to change email.")
            dup = db.execute(
                select(User).where(User.email == new_email, User.id != current_user.id)
            ).scalar_one_or_none()
            if dup:
                raise HTTPException(status_code=409, detail="Email is already registered.")
            current_user.email = new_email

    db.commit()
    db.refresh(current_user)
    return get_profile(Response(), current_user, db)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")

    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    revoke_all_user_tokens(db, current_user.id)
    return {"password_changed": True}


@router.delete("/account")
def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.password, current_user.hashed_password):
        raise HTTPException(status_code=401, detail="Password confirmation failed.")

    db.delete(current_user)
    db.commit()
    settings = get_settings()
    response.delete_cookie("ps_refresh_token", path="/api/auth", samesite="lax", secure=settings.COOKIE_SECURE)
    return {"deleted": True}


@router.get("/preferences", response_model=UserPreferenceResponse)
def get_preferences(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferenceResponse:
    response.headers["Cache-Control"] = "no-store"
    prefs = _get_or_create_prefs(db, current_user)
    return _prefs_to_response(prefs)


@router.patch("/preferences", response_model=UserPreferenceResponse)
def update_preferences(
    payload: UserPreferenceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferenceResponse:
    prefs = _get_or_create_prefs(db, current_user)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(prefs, field, value)
    record_activity(db, current_user.id, "PREFERENCES_UPDATED", "user_preferences", str(prefs.id))
    db.commit()
    db.refresh(prefs)
    return _prefs_to_response(prefs)


@router.post("/preferences/reset", response_model=UserPreferenceResponse)
def reset_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferenceResponse:
    prefs = _get_or_create_prefs(db, current_user)
    prefs.theme = "light"
    prefs.default_detection_mode = "hybrid"
    prefs.ai_confidence_threshold = 0.3
    prefs.default_redaction_method = "redact"
    prefs.enabled_pii_categories = get_default_enabled_categories()
    prefs.masking_configuration = {"visible_start": 1, "visible_end": 4, "mask_char": "X"}
    prefs.default_privacy_preset = "general"
    prefs.default_export_format = "pdf"
    prefs.original_file_retention_days = 30
    prefs.output_file_retention_days = 30
    prefs.auto_delete_originals = False
    prefs.preferences = {}
    record_activity(db, current_user.id, "PREFERENCES_UPDATED", "user_preferences", str(prefs.id), metadata={"reset": True})
    db.commit()
    db.refresh(prefs)
    return _prefs_to_response(prefs)
