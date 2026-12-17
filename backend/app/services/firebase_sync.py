"""Optional Cloud Firestore & Firebase Auth Admin REST Sync (zero C-extension dependencies)."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
import jwt

from app.core.config import get_settings
from app.core.logging import logger


_TOKEN_CACHE: Dict[str, Any] = {"access_token": None, "expires_at": 0.0}


def _load_service_account() -> Optional[Dict[str, Any]]:
    settings = get_settings()
    raw = settings.FIREBASE_SERVICE_ACCOUNT_JSON.strip()
    if not raw:
        return None
    try:
        if raw.startswith("{"):
            return json.loads(raw)
        path = Path(raw)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Unable to parse FIREBASE_SERVICE_ACCOUNT_JSON", extra={"extra_data": {"error": str(exc)}})
    return None


async def _get_google_access_token() -> Optional[str]:
    now = time.time()
    if _TOKEN_CACHE["access_token"] and now < float(_TOKEN_CACHE["expires_at"]) - 60:
        return _TOKEN_CACHE["access_token"]

    sa = _load_service_account()
    if not sa or "private_key" not in sa or "client_email" not in sa:
        return None

    iat = int(now)
    assertion = jwt.encode(
        {
            "iss": sa["client_email"],
            "scope": (
                "https://www.googleapis.com/auth/datastore "
                "https://www.googleapis.com/auth/identitytoolkit "
                "https://www.googleapis.com/auth/firebase.database "
                "https://www.googleapis.com/auth/userinfo.email"
            ),
            "aud": "https://oauth2.googleapis.com/token",
            "iat": iat,
            "exp": iat + 3600,
        },
        sa["private_key"],
        algorithm="RS256",
    )

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion,
                },
            )
            if res.status_code == 200:
                body = res.json()
                _TOKEN_CACHE["access_token"] = body["access_token"]
                _TOKEN_CACHE["expires_at"] = now + float(body.get("expires_in", 3600))
                return body["access_token"]
    except Exception as exc:
        logger.warning("Google OAuth2 token exchange failed", extra={"extra_data": {"error": str(exc)}})
    return None


def _to_firestore_value(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, datetime):
        dt = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return {"timestampValue": dt.isoformat().replace("+00:00", "Z")}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {str(k): _to_firestore_value(v) for k, v in val.items()}}}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_firestore_value(v) for v in val]}}
    return {"stringValue": str(val)}


async def sync_document_to_firestore(collection: str, doc_id: str, data: Dict[str, Any]) -> bool:
    """Upsert a document into Cloud Firestore via REST when Firestore sync is enabled."""
    settings = get_settings()
    if not settings.firestore_sync_configured:
        return False

    token = await _get_google_access_token()
    if not token:
        return False

    url = (
        f"https://firestore.googleapis.com/v1/projects/{settings.FIREBASE_PROJECT_ID.strip()}"
        f"/databases/(default)/documents/{collection}/{doc_id}"
    )
    payload = {"fields": {str(k): _to_firestore_value(v) for k, v in data.items()}}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.patch(url, json=payload, headers={"Authorization": f"Bearer {token}"})
            return res.status_code in (200, 201)
    except Exception as exc:
        logger.warning("Firestore document sync failed", extra={"extra_data": {"collection": collection, "error": str(exc)}})
        return False


async def set_firebase_custom_role(firebase_uid: str, role: str) -> bool:
    """Set authoritative custom claim {role} on a Firebase Auth user via Identity Toolkit REST API."""
    settings = get_settings()
    if not settings.firebase_configured or not firebase_uid:
        return False

    token = await _get_google_access_token()
    if not token:
        return False

    url = f"https://identitytoolkit.googleapis.com/v1/projects/{settings.FIREBASE_PROJECT_ID.strip()}/accounts:update"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(
                url,
                json={"localId": firebase_uid, "customAttributes": json.dumps({"role": role})},
                headers={"Authorization": f"Bearer {token}"},
            )
            return res.status_code == 200
    except Exception as exc:
        logger.warning("Firebase custom role sync failed", extra={"extra_data": {"error": str(exc)}})
        return False


async def sync_live_telemetry_to_rtdb(meter_code: str, payload: Dict[str, Any]) -> bool:
    """Mirror latest meter reading to Firebase Realtime Database /telemetry_live/{meter_code}.json."""
    settings = get_settings()
    if not settings.firestore_sync_configured or not settings.FIREBASE_DATABASE_URL.strip():
        return False

    token = await _get_google_access_token()
    if not token:
        return False

    base_url = settings.FIREBASE_DATABASE_URL.rstrip("/")
    url = f"{base_url}/telemetry_live/{meter_code}.json"
    safe_payload = {
        k: (v.isoformat() if isinstance(v, datetime) else v)
        for k, v in payload.items()
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.put(
                url,
                json=safe_payload,
                headers={"Authorization": f"Bearer {token}"},
            )
            return res.status_code in (200, 201)
    except Exception as exc:
        logger.warning("Firebase RTDB sync failed", extra={"extra_data": {"meter": meter_code, "error": str(exc)}})
        return False
