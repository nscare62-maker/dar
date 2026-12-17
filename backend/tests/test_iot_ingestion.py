"""IoT device registration, key authentication, meter binding, and payload validation tests."""

import pytest

from tests.conftest import login_as


@pytest.mark.asyncio
async def test_iot_device_registration_auth_and_ingestion_flow(client):
    admin_hdrs = await login_as(client, "admin@gridguard.ai", "GridGuardAdmin!2026")

    # 1. Create a production consumer & production meter
    c_res = await client.post(
        "/api/v1/consumers",
        headers=admin_hdrs,
        json={
            "consumer_code": "PROD-CON-01",
            "full_name": "Hardware Test Consumer",
            "email": "hw@example.com",
            "address": "Lab Bench 1",
            "contact_number": "9000011111",
            "connection_type": "Commercial",
            "tariff_category": "LT-2 Commercial",
            "record_source": "production",
        },
    )
    assert c_res.status_code == 201, c_res.text
    consumer_id = c_res.json()["id"]

    m_res = await client.post(
        "/api/v1/meters",
        headers=admin_hdrs,
        json={
            "meter_code": "MTR-HW-001",
            "consumer_id": consumer_id,
            "meter_type": "consumer",
            "status": "Offline",
            "record_source": "production",
        },
    )
    assert m_res.status_code == 201, m_res.text
    meter_uuid = m_res.json()["id"]

    # 2. Register ESP32 device bound to MTR-HW-001
    dev_res = await client.post(
        "/api/v1/iot/devices",
        headers=admin_hdrs,
        json={
            "device_id": "ESP32_LAB_01",
            "meter_id": meter_uuid,
            "device_name": "Lab PZEM-004T Node",
        },
    )
    assert dev_res.status_code == 201, dev_res.text
    api_key = dev_res.json()["api_key"]
    dev_uuid = dev_res.json()["device"]["id"]

    valid_payload = {
        "device_id": "ESP32_LAB_01",
        "meter_id": "MTR-HW-001",
        "voltage": 230.5,
        "current": 4.2,
        "power": 968.1,
        "energy_kwh": 5.8,
        "power_factor": 0.96,
        "timestamp": "2026-12-17T10:30:00Z",
    }

    # 3. Missing key rejected (401)
    r_no_key = await client.post("/api/v1/iot/readings", json=valid_payload)
    assert r_no_key.status_code == 401

    # 4. Wrong key rejected (401)
    r_bad_key = await client.post(
        "/api/v1/iot/readings",
        json=valid_payload,
        headers={"X-Device-ID": "ESP32_LAB_01", "X-Device-Key": "gg_dev_invalid_secret"},
    )
    assert r_bad_key.status_code == 401

    # 5. Spoofed meter_id rejected (403)
    r_wrong_meter = await client.post(
        "/api/v1/iot/readings",
        json={**valid_payload, "meter_id": "SIM-MTR-001"},
        headers={"X-Device-ID": "ESP32_LAB_01", "X-Device-Key": api_key},
    )
    assert r_wrong_meter.status_code == 403

    # 6. Out-of-bounds voltage rejected (422)
    r_bad_bounds = await client.post(
        "/api/v1/iot/readings",
        json={**valid_payload, "voltage": 9999.0},
        headers={"X-Device-ID": "ESP32_LAB_01", "X-Device-Key": api_key},
    )
    assert r_bad_bounds.status_code == 422

    # 7. Valid authenticated payload accepted (201) and tagged as measured IoT
    r_ok = await client.post(
        "/api/v1/iot/readings",
        json=valid_payload,
        headers={"X-Device-ID": "ESP32_LAB_01", "X-Device-Key": api_key},
    )
    assert r_ok.status_code == 201, r_ok.text
    assert r_ok.json()["data_source"] == "iot"
    assert r_ok.json()["measurement_type"] == "measured"

    # Verify Live IoT dashboard & readings reflect the real ESP32 packet (not simulation data)
    iot_dash = await client.get("/api/v1/dashboard?mode=iot", headers=admin_hdrs)
    assert iot_dash.status_code == 200
    assert iot_dash.json()["has_hardware_connectivity"] is True
    assert iot_dash.json()["kpis"]["total_consumers"] == 1

    iot_read = await client.get("/api/v1/readings?mode=iot", headers=admin_hdrs)
    assert iot_read.status_code == 200
    assert any(item["meter_code"] == "MTR-HW-001" for item in iot_read.json()["items"])

    # 8. Revoking device blocks subsequent telemetry (403)
    rev = await client.post(f"/api/v1/iot/devices/{dev_uuid}/revoke", headers=admin_hdrs)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"

    r_revoked = await client.post(
        "/api/v1/iot/readings",
        json=valid_payload,
        headers={"X-Device-ID": "ESP32_LAB_01", "X-Device-Key": api_key},
    )
    assert r_revoked.status_code == 403
