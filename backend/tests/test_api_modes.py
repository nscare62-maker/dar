"""Tests verifying strict isolation between Simulation Mode and Live IoT Mode across APIs."""

import pytest

from tests.conftest import login_as


@pytest.mark.asyncio
async def test_simulation_and_live_iot_modes_strictly_separated(client):
    admin_hdrs = await login_as(client, "admin@gridguard.ai", "GridGuardAdmin!2026")

    # Query Simulation Mode dashboard
    sim_dash = await client.get("/api/v1/dashboard?mode=simulation", headers=admin_hdrs)
    assert sim_dash.status_code == 200
    sim_data = sim_dash.json()
    assert sim_data["operating_mode"] == "simulation"
    assert sim_data["kpis"]["total_consumers"] >= 8
    assert sim_data["kpis"]["total_energy_kwh"] > 0

    # Query Simulation Mode readings — only simulation source
    sim_readings = await client.get("/api/v1/readings?mode=simulation", headers=admin_hdrs)
    assert sim_readings.status_code == 200
    for item in sim_readings.json()["items"]:
        assert item["data_source"] == "simulation"
        assert item["measurement_type"] == "simulated"

    # Query Live IoT Mode readings — NEVER returns simulated readings
    iot_readings = await client.get("/api/v1/readings?mode=iot", headers=admin_hdrs)
    assert iot_readings.status_code == 200
    for item in iot_readings.json()["items"]:
        assert item["data_source"] == "iot"
        assert item["measurement_type"] == "measured"

    # Verify meter coordinates start null (never invented) and can be explicitly set
    meters_res = await client.get("/api/v1/meters?mode=simulation", headers=admin_hdrs)
    assert meters_res.status_code == 200
    first_meter = meters_res.json()["items"][0]
    assert first_meter["latitude"] is None
    assert first_meter["longitude"] is None

    coord_res = await client.put(
        f"/api/v1/meters/{first_meter['id']}/coordinates",
        headers=admin_hdrs,
        json={"latitude": 28.6139, "longitude": 77.2090, "location_label": "Verified Feeder Site"},
    )
    assert coord_res.status_code == 200
    assert coord_res.json()["latitude"] == pytest.approx(28.6139, abs=1e-4)
