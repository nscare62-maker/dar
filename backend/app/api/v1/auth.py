"""Authentication routes: /me, local dev login (when enabled), and auth config metadata."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    AuthenticatedUser,
    create_local_access_token,
    get_current_user,
    verify_password,
)
from app.db.database import get_db
from app.db.models import Profile
from app.services.audit import write_audit_log


router = APIRouter(prefix="/auth", tags=["Authentication"])


class LocalLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    auth_provider: str
    user: dict


@router.get("/config")
async def auth_config():
    settings = get_settings()
    return {
        "firebase_enabled": settings.firebase_configured,
        "firebase_project_id": settings.FIREBASE_PROJECT_ID,
        "firestore_sync_enabled": settings.firestore_sync_configured,
        "local_demo_auth_enabled": settings.ALLOW_LOCAL_DEMO_AUTH,
        "demo_accounts": [
            {"email": "admin@gridguard.ai", "role": "Admin"},
            {"email": "operator@gridguard.ai", "role": "Operator"},
            {"email": "inspector@gridguard.ai", "role": "Inspector"},
            {"email": "viewer@gridguard.ai", "role": "Viewer"},
        ]
        if settings.ALLOW_LOCAL_DEMO_AUTH
        else [],
    }


@router.post("/login", response_model=LoginResponse)
async def local_login(
    payload: LocalLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Local development email/password sign-in when Firebase Auth is not configured."""
    settings = get_settings()
    if not settings.ALLOW_LOCAL_DEMO_AUTH:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Local demo login is disabled. Authenticate via Firebase Auth.",
        )

    profile = (
        await db.execute(select(Profile).where(Profile.email == payload.email.lower()))
    ).scalar_one_or_none()
    if profile is None or not profile.local_password_hash or not verify_password(payload.password, profile.local_password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not profile.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    token = create_local_access_token(
        user_id=profile.id,
        email=profile.email,
        role=profile.role,
        full_name=profile.full_name,
    )
    await write_audit_log(
        db,
        actor_id=profile.id,
        actor_email=profile.email,
        actor_role=profile.role,
        action="USER_LOGIN",
        entity_type="profile",
        entity_id=str(profile.id),
        details={"provider": "local_demo"},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()

    return LoginResponse(
        access_token=token,
        auth_provider="local_demo",
        user={
            "id": str(profile.id),
            "email": profile.email,
            "full_name": profile.full_name,
            "role": profile.role,
            "department": profile.department,
        },
    )


@router.get("/me")
async def get_me(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = (await db.execute(select(Profile).where(Profile.id == current_user.id))).scalar_one_or_none()
    return {
        "id": str(current_user.id),
        "firebase_uid": current_user.firebase_uid,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "department": profile.department if profile else "Grid Operations",
        "auth_provider": current_user.auth_provider,
    }
