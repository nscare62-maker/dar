"""Simulation engine tests verifying realistic data generation and manual injection."""

import pytest

from app.db.database import AsyncSessionLocal
from app.simulation.engine import inject_simulation_anomaly, run_simulation_tick
from tests.conftest import login_as


@pytest.mark.asyncio
async def test_simulation_tick_and_anomaly_injection(client):
    op_hdrs = await login_as(client, "operator@gridguard.ai", "GridGuardOper!2026")

    # Ensure we are in simulation mode
    res_mode = await client.patch(
        "/api/v1/simulation/settings",
        headers=op_hdrs,
        json={"operating_mode": "simulation"},
    )
    assert res_mode.status_code == 200
    assert res_mode.json()["operating_mode"] == "simulation"

    res_tick = await client.post("/api/v1/simulation/tick", headers=op_hdrs)
    assert res_tick.status_code == 200
    body = res_tick.json()
    assert body["skipped"] is False
    assert body["generated_readings"] >= 1

    # Inject sudden spike manually
    res_inject = await client.post(
        "/api/v1/simulation/inject",
        headers=op_hdrs,
        json={"anomaly_kind": "sudden_spike"},
    )
    assert res_inject.status_code == 200
    inj = res_inject.json()
    assert inj["anomaly_score"] >= 0.35
    assert inj["risk_category"] in ("Low", "Medium", "High", "Critical")


@pytest.mark.asyncio
async def test_simulation_engine_skips_when_live_iot_mode():
    async with AsyncSessionLocal() as db:
        from app.simulation.engine import get_or_create_sim_settings

        s = await get_or_create_sim_settings(db)
        prev = s.operating_mode
        s.operating_mode = "iot"
        await db.commit()
        try:
            res = await run_simulation_tick(db)
            assert res["skipped"] is True
        finally:
            s.operating_mode = prev
            await db.commit()
