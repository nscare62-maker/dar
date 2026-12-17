"""Authentication, Firebase JWKS RS256 ID token verification, RBAC, and IoT device auth."""

import hashlib
import hmac
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, Optional, Tuple

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import logger
from app.db.database import get_db
from app.db.models import Profile


VALID_ROLES = ("Admin", "Operator", "Inspector", "Viewer")
FIREBASE_JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedUser:
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    auth_provider: str  # 'firebase' | 'local_demo'
    firebase_uid: Optional[str] = None


def sanitize_text(value: Optional[str], max_len: int = 500) -> str:
    """Strip unsafe control characters and normalize whitespace."""
    if value is None:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value)).strip()
    return cleaned[:max_len]


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """PBKDF2-HMAC-SHA256 password hash for local demo accounts."""
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_val}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_val, hex_digest = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt_val)
        return hmac.compare_digest(candidate, stored_hash)
    except ValueError:
        return False


def generate_device_api_key() -> Tuple[str, str, str]:
    """Generate an ESP32 API key, returning (plaintext_key, prefix, hmac_sha256_hash)."""
    raw_token = f"gg_dev_{secrets.token_urlsafe(32)}"
    prefix = raw_token[:14]
    key_hash = hash_device_api_key(raw_token)
    return raw_token, prefix, key_hash


def hash_device_api_key(raw_key: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.IOT_DEVICE_HMAC_PEPPER.encode("utf-8"),
        raw_key.strip().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_device_api_key(raw_key: str, expected_hash: str) -> bool:
    if not raw_key or not expected_hash:
        return False
    return hmac.compare_digest(hash_device_api_key(raw_key), expected_hash)


def create_local_access_token(user_id: uuid.UUID, email: str, role: str, full_name: str, expires_hours: int = 12) -> str:
    """Issue a signed JWT for local demo authentication (when Firebase is not configured)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "aud": "authenticated",
        "iss": "gridguard-local-auth",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
        "role": role,
        "name": full_name,
    }
    return jwt.encode(payload, settings.LOCAL_JWT_SECRET, algorithm="HS256")


@lru_cache(maxsize=2)
def _get_jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)


def verify_jwt_token(token: str) -> Tuple[Dict[str, Any], str]:
    """
    Verify JWT against Firebase Auth Google JWK public keys (RS256) when
    FIREBASE_PROJECT_ID is configured, or against local dev JWT secret when
    local demo auth is enabled.
    Never trusts unverified JWT payloads or browser-supplied user IDs/roles.
    """
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token.",
        ) from exc

    alg = header.get("alg", "HS256")

    if settings.firebase_configured and alg == "RS256":
        project_id = settings.FIREBASE_PROJECT_ID.strip()
        issuer = f"https://securetoken.google.com/{project_id}"
        try:
            signing_key = _get_jwks_client(FIREBASE_JWKS_URL).get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=project_id,
                issuer=issuer,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
            sub = str(claims.get("sub") or "").strip()
            if not sub or len(sub) > 128:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Firebase subject claim.")
            auth_time = claims.get("auth_time")
            if auth_time is not None and int(auth_time) > int(datetime.now(timezone.utc).timestamp()) + 300:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Firebase auth_time claim.")
            return claims, "firebase"
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Firebase ID token verification failed", extra={"extra_data": {"error": str(exc)}})
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired Firebase authentication token.",
            ) from exc

    if settings.ALLOW_LOCAL_DEMO_AUTH and alg == "HS256":
        try:
            claims = jwt.decode(
                token,
                settings.LOCAL_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
                issuer="gridguard-local-auth",
            )
            return claims, "local_demo"
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token.",
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication provider verification could not validate this token.",
    )


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims, provider = verify_jwt_token(credentials.credentials)
    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject claim.")

    profile: Optional[Profile] = None
    if provider == "firebase":
        profile = (await db.execute(select(Profile).where(Profile.firebase_uid == sub))).scalar_one_or_none()
        email_claim = str(claims.get("email") or "").lower().strip()
        if profile is None and email_claim:
            profile = (await db.execute(select(Profile).where(Profile.email == email_claim))).scalar_one_or_none()
            if profile is not None:
                profile.firebase_uid = sub
                await db.commit()
                await db.refresh(profile)

        if profile is None:
            # Provision profile for verified Firebase user on first backend request.
            # Trust ONLY signed Firebase Custom Claim 'role' (Admin SDK set), or bootstrap
            # the very first Admin when INITIAL_ADMIN_EMAIL matches and no Admin exists yet.
            custom_role = claims.get("role")
            safe_role = custom_role if custom_role in VALID_ROLES else "Viewer"
            init_admin = get_settings().INITIAL_ADMIN_EMAIL.strip().lower()
            if safe_role == "Viewer" and init_admin and email_claim == init_admin:
                existing_admin = (
                    await db.execute(select(Profile.id).where(Profile.role == "Admin").limit(1))
                ).scalar_one_or_none()
                if existing_admin is None:
                    safe_role = "Admin"

            email = email_claim or f"{sub}@firebase.gridguard.local"
            full_name = sanitize_text(claims.get("name"), max_len=120) or email.split("@")[0]

            profile = Profile(
                id=uuid.uuid4(),
                firebase_uid=sub,
                email=email,
                full_name=full_name,
                role=safe_role,
                department="Grid Operations",
                is_active=True,
            )
            db.add(profile)
            await db.commit()
            await db.refresh(profile)
    else:
        try:
            user_uuid = uuid.UUID(sub)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid subject identifier.") from exc
        profile = (await db.execute(select(Profile).where(Profile.id == user_uuid))).scalar_one_or_none()
        if profile is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User profile not found.")

    if not profile.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    request.state.user_id = str(profile.id)
    request.state.user_role = profile.role
    return AuthenticatedUser(
        id=profile.id,
        email=profile.email,
        full_name=profile.full_name,
        role=profile.role,
        auth_provider=provider,
        firebase_uid=profile.firebase_uid,
    )


def require_roles(*allowed_roles: str):
    """Dependency enforcing authoritative backend role checks."""
    async def _dependency(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return user

    return _dependency
