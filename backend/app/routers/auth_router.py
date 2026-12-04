"""Business owner registration, authentication, and account recovery."""

import hashlib
import logging
import re
import secrets
import smtplib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator, field_validator
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import bearer_scheme, create_access_token, decode_access_token, get_current_owner, hash_password, verify_password
from app.config import get_settings
from app.database import get_db
from app.email_service import EmailConfigurationError, send_auth_email
from app.models import BusinessOwner, BusinessSettings, OwnerAuthToken, OwnerSession, ScheduledTask
from app.tenant_demo import seed_owner_demo_data

router = APIRouter(prefix="/api/auth", tags=["Owner Authentication"])
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
logger = logging.getLogger(__name__)


class OwnerLoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=1, max_length=72)
    remember_me: bool = False


class OwnerRegistrationRequest(BaseModel):
    owner_name: str = Field(min_length=2, max_length=160)
    shop_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=160)
    phone_number: str = Field(min_length=5, max_length=40)
    password: str = Field(min_length=10, max_length=72)
    confirm_password: str = Field(min_length=10, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Enter a valid email address.")
        return email

    @field_validator("owner_name", "shop_name", "phone_number")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required.")
        return cleaned

    @model_validator(mode="after")
    def validate_passwords(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if len(self.password.encode("utf-8")) > 72:
            raise ValueError("Password must be no more than 72 UTF-8 bytes.")
        return self


class EmailTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Enter a valid email address.")
        return email


class ResetPasswordRequest(EmailTokenRequest):
    password: str = Field(min_length=10, max_length=72)
    confirm_password: str = Field(min_length=10, max_length=72)

    @model_validator(mode="after")
    def validate_passwords(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if len(self.password.encode("utf-8")) > 72:
            raise ValueError("Password must be no more than 72 UTF-8 bytes.")
        return self


class OwnerProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    business_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=160)
    phone_number: str = Field(min_length=5, max_length=40)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Enter a valid email address.")
        return email

    @field_validator("full_name", "business_name", "phone_number")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required.")
        return cleaned


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=10, max_length=72)
    confirm_password: str = Field(min_length=10, max_length=72)

    @model_validator(mode="after")
    def validate_passwords(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if len(self.new_password.encode("utf-8")) > 72:
            raise ValueError("Password must be no more than 72 UTF-8 bytes.")
        return self


def _owner_response(owner: BusinessOwner) -> dict:
    return {
        "id": owner.id,
        "owner_id": owner.owner_code,
        "business_id": owner.business_id,
        "username": owner.username,
        "email": owner.email,
        "full_name": owner.full_name,
        "phone_number": owner.phone_number,
        "business_name": owner.business_name,
        "role": owner.role,
        "is_email_verified": owner.is_email_verified,
    }


def _new_auth_token(db: Session, owner: BusinessOwner, purpose: str) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
        minutes=get_settings().auth_token_expire_minutes
    )
    db.add(
        OwnerAuthToken(
            owner_id=owner.id,
            token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
            purpose=purpose,
            expires_at=expires_at,
        )
    )
    return token


def _send_owner_email(owner: BusinessOwner, token: str, purpose: str) -> None:
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    if purpose == "verify_email":
        link = f"{base_url}/verify-email?token={token}"
        subject = "Verify your RK Fashion World owner account"
        body = (
            f"Hello {owner.full_name},\n\n"
            f"Verify your owner account for {owner.business_name} using this link:\n{link}\n\n"
            f"This link expires in {settings.auth_token_expire_minutes} minutes."
        )
    else:
        link = f"{base_url}/reset-password?token={token}"
        subject = "Reset your RK Fashion World password"
        body = (
            f"Hello {owner.full_name},\n\n"
            f"Reset the password for your {owner.business_name} owner account using this link:\n{link}\n\n"
            f"If you did not request this, you can ignore this email. "
            f"This link expires in {settings.auth_token_expire_minutes} minutes."
        )
    send_auth_email(owner.email, subject, body)


def _send_email_or_503(owner: BusinessOwner, token: str, purpose: str) -> None:
    try:
        _send_owner_email(owner, token, purpose)
    except (EmailConfigurationError, smtplib.SMTPException, OSError) as exc:
        settings = get_settings()
        error_message = str(exc)
        for secret in (
            settings.smtp_password,
            "".join(settings.smtp_password.split()),
            settings.smtp_username,
            settings.smtp_from_email,
        ):
            if secret:
                error_message = error_message.replace(secret, "[REDACTED]")
        logger.error(
            "Owner authentication email delivery failed: owner_id=%s purpose=%s "
            "smtp_host=%s smtp_port=%s smtp_username_configured=%s "
            "smtp_password_configured=%s smtp_from_email_configured=%s "
            "smtp_use_tls=%s exception_type=%s error=%s",
            owner.id,
            purpose,
            settings.smtp_host or "<empty>",
            settings.smtp_port,
            bool(settings.smtp_username),
            bool(settings.smtp_password),
            bool(settings.smtp_from_email),
            settings.smtp_use_tls,
            type(exc).__name__,
            error_message,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication email could not be delivered. Please try again later.",
        ) from exc


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def owner_register(body: OwnerRegistrationRequest, db: Session = Depends(get_db)):
    existing = (
        db.query(BusinessOwner)
        .filter(or_(BusinessOwner.email.ilike(body.email), BusinessOwner.username.ilike(body.email)))
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An owner account already uses this email.")

    owner = BusinessOwner(
        username=body.email,
        email=body.email,
        full_name=body.owner_name,
        business_name=body.shop_name,
        phone_number=body.phone_number,
        password_hash=hash_password(body.password),
        role="owner",
        is_email_verified=False,
    )
    db.add(owner)
    try:
        db.flush()
        owner.owner_code = f"OWN-{owner.id:08d}"
        owner.business_id = f"BIZ-{owner.id:08d}"
        db.add(BusinessSettings(owner_id=owner.id, business_name=body.shop_name))
        db.add_all(
            [
                ScheduledTask(
                    owner_id=owner.id,
                    job_name=f"business_monitoring_scan:{owner.id}",
                    description="Scans this business for inventory, order, supplier, and payment alerts.",
                    schedule_cron="Every 15 minutes",
                    last_status="Ready",
                    last_summary="Awaiting initial scan",
                    is_enabled=True,
                ),
                ScheduledTask(
                    owner_id=owner.id,
                    job_name=f"daily_business_report:{owner.id}",
                    description="Generates this business's daily sales and operations report.",
                    schedule_cron="Daily at 8:00 PM",
                    last_status="Ready",
                    last_summary="Scheduled for 8:00 PM daily",
                    is_enabled=True,
                ),
            ]
        )
        db.flush()
        seed_owner_demo_data(db, owner)
        token = _new_auth_token(db, owner, "verify_email")
        db.flush()
        _send_email_or_503(owner, token, "verify_email")
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An owner account already uses this email.") from exc

    return {
        "message": "Registration complete. Check your email to verify your owner account.",
        "owner": _owner_response(owner),
    }


@router.post("/verify-email")
def verify_owner_email(body: EmailTokenRequest, db: Session = Depends(get_db)):
    record = (
        db.query(OwnerAuthToken)
        .filter(
            OwnerAuthToken.token_hash == hashlib.sha256(body.token.encode("utf-8")).hexdigest(),
            OwnerAuthToken.purpose == "verify_email",
            OwnerAuthToken.used_at.is_(None),
            OwnerAuthToken.expires_at > _now(),
        )
        .first()
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification link is invalid or expired.")

    owner = db.query(BusinessOwner).filter(BusinessOwner.id == record.owner_id).first()
    if not owner:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification link is invalid or expired.")
    owner.is_email_verified = True
    record.used_at = _now()
    db.commit()
    return {"message": "Email verified. You can now sign in."}


@router.post("/login")
def owner_login(body: OwnerLoginRequest, db: Session = Depends(get_db)):
    ident = body.identifier.strip()
    owner = (
        db.query(BusinessOwner)
        .filter(
            or_(
                BusinessOwner.email.ilike(ident),
                BusinessOwner.username.ilike(ident),
            ),
            BusinessOwner.role == "owner",
        )
        .first()
    )
    if not owner or not verify_password(body.password, owner.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid business owner credentials.",
        )
    if not owner.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before signing in.",
        )

    token, token_id, expires_at = create_access_token(owner, remember_me=body.remember_me)
    db.add(OwnerSession(owner_id=owner.id, token_id=token_id, expires_at=expires_at))
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "owner": _owner_response(owner),
    }


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_owner_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    owner = (
        db.query(BusinessOwner)
        .filter(BusinessOwner.email.ilike(body.email), BusinessOwner.is_email_verified.is_(True))
        .first()
    )
    if owner:
        token = _new_auth_token(db, owner, "reset_password")
        db.flush()
        _send_email_or_503(owner, token, "reset_password")
        db.commit()
    return {"message": "If an owner account exists for that email, password reset instructions have been sent."}


@router.post("/reset-password")
def reset_owner_password(body: ResetPasswordRequest, db: Session = Depends(get_db)):
    record = (
        db.query(OwnerAuthToken)
        .filter(
            OwnerAuthToken.token_hash == hashlib.sha256(body.token.encode("utf-8")).hexdigest(),
            OwnerAuthToken.purpose == "reset_password",
            OwnerAuthToken.used_at.is_(None),
            OwnerAuthToken.expires_at > _now(),
        )
        .first()
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset link is invalid or expired.")

    owner = db.query(BusinessOwner).filter(BusinessOwner.id == record.owner_id).first()
    if not owner:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset link is invalid or expired.")
    owner.password_hash = hash_password(body.password)
    record.used_at = _now()
    db.query(OwnerSession).filter(
        OwnerSession.owner_id == owner.id,
        OwnerSession.revoked_at.is_(None),
    ).update({OwnerSession.revoked_at: _now()}, synchronize_session=False)
    db.commit()
    return {"message": "Password updated. Please sign in with your new password."}


@router.post("/logout")
def owner_logout(
    owner: BusinessOwner = Depends(get_current_owner),
    credentials=Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    payload = decode_access_token(credentials.credentials)
    session = (
        db.query(OwnerSession)
        .filter(
            OwnerSession.owner_id == owner.id,
            OwnerSession.token_id == payload["jti"],
            OwnerSession.revoked_at.is_(None),
        )
        .first()
    )
    if session:
        session.revoked_at = _now()
        db.commit()
    return {"message": "Signed out successfully."}


@router.get("/me")
def get_owner_profile(owner: BusinessOwner = Depends(get_current_owner)):
    return _owner_response(owner)


@router.patch("/me")
def update_owner_profile(
    body: OwnerProfileUpdateRequest,
    owner: BusinessOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(BusinessOwner)
        .filter(
            or_(BusinessOwner.email.ilike(body.email), BusinessOwner.username.ilike(body.email)),
            BusinessOwner.id != owner.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An owner account already uses this email.",
        )

    try:
        email_changed = body.email != owner.email.casefold()
        owner.full_name = body.full_name
        owner.business_name = body.business_name
        owner.phone_number = body.phone_number
        owner.email = body.email
        business_settings = (
            db.query(BusinessSettings)
            .filter(BusinessSettings.owner_id == owner.id)
            .first()
        )
        if business_settings:
            business_settings.business_name = body.business_name
        message = "Owner profile updated successfully."

        if email_changed:
            now = _now()
            owner.is_email_verified = False
            db.query(OwnerSession).filter(
                OwnerSession.owner_id == owner.id,
                OwnerSession.revoked_at.is_(None),
            ).update({OwnerSession.revoked_at: now}, synchronize_session=False)
            db.query(OwnerAuthToken).filter(
                OwnerAuthToken.owner_id == owner.id,
                OwnerAuthToken.purpose == "verify_email",
                OwnerAuthToken.used_at.is_(None),
            ).update({OwnerAuthToken.used_at: now}, synchronize_session=False)
            token = _new_auth_token(db, owner, "verify_email")
            db.flush()
            _send_email_or_503(owner, token, "verify_email")
            message = "Profile updated. Verify your new email address before signing in."

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An owner account already uses this email.",
        ) from exc

    return {
        "message": message,
        "email_verification_required": email_changed,
        "owner": _owner_response(owner),
    }


@router.post("/change-password")
def change_owner_password(
    body: ChangePasswordRequest,
    owner: BusinessOwner = Depends(get_current_owner),
    credentials=Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in as Business Owner.",
        )
    if not verify_password(body.current_password, owner.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    current_session_id = decode_access_token(credentials.credentials)["jti"]
    owner.password_hash = hash_password(body.new_password)
    db.query(OwnerSession).filter(
        OwnerSession.owner_id == owner.id,
        OwnerSession.token_id != current_session_id,
        OwnerSession.revoked_at.is_(None),
    ).update({OwnerSession.revoked_at: _now()}, synchronize_session=False)
    db.commit()
    return {"message": "Password changed successfully."}
