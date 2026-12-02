"""Business Owner authentication router (strictly owner-only, no customer auth)."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_owner, verify_password
from app.database import get_db
from app.models import BusinessOwner

router = APIRouter(prefix="/api/auth", tags=["Owner Authentication"])


class OwnerLoginRequest(BaseModel):
    identifier: str
    password: str
    remember_me: bool = False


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

    token = create_access_token(owner, remember_me=body.remember_me)
    return {
        "access_token": token,
        "token_type": "bearer",
        "owner": {
            "id": owner.id,
            "username": owner.username,
            "email": owner.email,
            "full_name": owner.full_name,
            "role": owner.role,
        },
    }


@router.get("/me")
def get_owner_profile(owner: BusinessOwner = Depends(get_current_owner)):
    return {
        "id": owner.id,
        "username": owner.username,
        "email": owner.email,
        "full_name": owner.full_name,
        "role": owner.role,
    }
