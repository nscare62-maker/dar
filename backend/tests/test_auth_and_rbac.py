"""Authentication, Firebase RS256 ID token verification, and RBAC permission tests."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest

from app.core import security
from app.core.config import get_settings
from tests.conftest import login_as


@pytest.mark.asyncio
async def test_unauthenticated_access_blocked(client):
    res = await client.get("/api/v1/dashboard")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_forged_jwt_rejected(client):
    forged = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "email": "attacker@example.com",
            "aud": "authenticated",
            "iss": "gridguard-local-auth",
            "app_metadata": {"role": "Admin"},
        },
        "wrong-signing-secret-must-be-at-least-32-bytes",
        algorithm="HS256",
    )
    res = await client.get("/api/v1/dashboard", headers={"Authorization": f"Bearer {forged}"})
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_role_permissions_enforced(client):
    admin_hdrs = await login_as(client, "admin@gridguard.ai", "GridGuardAdmin!2026")
    operator_hdrs = await login_as(client, "operator@gridguard.ai", "GridGuardOper!2026")
    inspector_hdrs = await login_as(client, "inspector@gridguard.ai", "GridGuardInsp!2026")
    viewer_hdrs = await login_as(client, "viewer@gridguard.ai", "GridGuardView!2026")

    # Viewer can read dashboard & anomalies
    assert (await client.get("/api/v1/dashboard", headers=viewer_hdrs)).status_code == 200
    assert (await client.get("/api/v1/anomalies", headers=viewer_hdrs)).status_code == 200

    # Viewer cannot create consumers or view audit logs
    res_viewer_create = await client.post(
        "/api/v1/consumers",
        headers=viewer_hdrs,
        json={
            "consumer_code": "CON-RBAC-1",
            "full_name": "Unauthorized Test",
            "email": "unauth@example.com",
            "address": "123 Grid Way",
            "contact_number": "9999999999",
            "connection_type": "Residential",
            "tariff_category": "LT-1 Domestic",
        },
    )
    assert res_viewer_create.status_code == 403
    assert (await client.get("/api/v1/settings/audit-logs", headers=viewer_hdrs)).status_code == 403

    # Inspector cannot change simulation settings or manage users
    assert (
        await client.patch(
            "/api/v1/simulation/settings",
            headers=inspector_hdrs,
            json={"operating_mode": "iot"},
        )
    ).status_code == 403
    assert (await client.get("/api/v1/settings/audit-logs", headers=inspector_hdrs)).status_code == 403

    # Operator can create consumer, cannot read admin audit logs
    assert (await client.get("/api/v1/settings/audit-logs", headers=operator_hdrs)).status_code == 403
    res_op_create = await client.post(
        "/api/v1/consumers",
        headers=operator_hdrs,
        json={
            "consumer_code": "CON-RBAC-OP",
            "full_name": "Operator Created Consumer",
            "email": "opcreated@example.com",
            "address": "45 Feeder Lane",
            "contact_number": "9888877777",
            "connection_type": "Commercial",
            "tariff_category": "LT-2 Commercial",
            "record_source": "simulation",
        },
    )
    assert res_op_create.status_code == 201
    created_id = res_op_create.json()["id"]

    # Operator cannot delete/deactivate consumer (Admin only)
    assert (await client.delete(f"/api/v1/consumers/{created_id}", headers=operator_hdrs)).status_code == 403

    # Admin can read audit logs and deactivate consumer
    assert (await client.get("/api/v1/settings/audit-logs", headers=admin_hdrs)).status_code == 200
    assert (await client.delete(f"/api/v1/consumers/{created_id}", headers=admin_hdrs)).status_code == 200


@pytest.mark.asyncio
async def test_firebase_rs256_id_token_verification_and_profile_provisioning(client, monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    now = datetime.now(timezone.utc)

    monkeypatch.setenv("FIREBASE_PROJECT_ID", "gridguard-firebase-test")
    get_settings.cache_clear()
    monkeypatch.setattr(
        security,
        "_get_jwks_client",
        lambda _url: SimpleNamespace(get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=public_key)),
    )

    try:
        fb_token = jwt.encode(
            {
                "iss": "https://securetoken.google.com/gridguard-firebase-test",
                "aud": "gridguard-firebase-test",
                "sub": "fbUidAlphanumeric987654",
                "email": "firebase.op@example.com",
                "name": "Firebase Operator",
                "role": "Operator",
                "auth_time": int(now.timestamp()),
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(hours=1)).timestamp()),
            },
            private_key,
            algorithm="RS256",
            headers={"kid": "test-fb-kid"},
        )

        me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fb_token}"})
        assert me_res.status_code == 200, me_res.text
        me = me_res.json()
        assert me["firebase_uid"] == "fbUidAlphanumeric987654"
        assert me["role"] == "Operator"
        assert me["auth_provider"] == "firebase"

        # Wrong audience Firebase token must be rejected
        bad_aud = jwt.encode(
            {
                "iss": "https://securetoken.google.com/gridguard-firebase-test",
                "aud": "wrong-project-id",
                "sub": "fbUidAlphanumeric987654",
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(hours=1)).timestamp()),
            },
            private_key,
            algorithm="RS256",
        )
        assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_aud}"})).status_code == 401
    finally:
        monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
        get_settings.cache_clear()
