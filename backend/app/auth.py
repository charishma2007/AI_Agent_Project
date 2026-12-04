"""Business owner authentication, password hashing, and JWT dependencies."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, reset_tenant_owner, set_tenant_owner
from app.models import BusinessOwner, OwnerSession

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be no more than 72 UTF-8 bytes.")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(owner: BusinessOwner, remember_me: bool = False):
    settings = get_settings()
    expire_minutes = settings.jwt_expire_minutes * (7 if remember_me else 1)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=expire_minutes)
    token_id = secrets.token_urlsafe(32)
    payload = {
        "sub": str(owner.id),
        "email": owner.email,
        "role": owner.role,
        "jti": token_id,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, token_id, expires_at.replace(tzinfo=None)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    if payload.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to Business Owner only.",
        )
    if not payload.get("sub") or not payload.get("jti"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )
    return payload


async def get_current_owner(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in as Business Owner.",
        )
    payload = decode_access_token(credentials.credentials)
    try:
        owner_id = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    active_session = (
        db.query(OwnerSession)
        .filter(
            OwnerSession.owner_id == owner_id,
            OwnerSession.token_id == payload["jti"],
            OwnerSession.revoked_at.is_(None),
            OwnerSession.expires_at > now,
        )
        .first()
    )
    owner = (
        db.query(BusinessOwner)
        .filter(BusinessOwner.id == owner_id, BusinessOwner.role == "owner")
        .first()
    )
    if not active_session or not owner:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer valid. Please sign in again.",
        )
    if not owner.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before signing in.",
        )

    tenant_token = set_tenant_owner(owner.id)
    try:
        yield owner
    finally:
        reset_tenant_owner(tenant_token)
