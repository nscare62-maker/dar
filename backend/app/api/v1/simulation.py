"""Simulation Mode controls, mode switch (SIMULATION | LIVE IOT), and manual anomaly injection."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles
from app.db.database import get_db
from app.schemas.simulation import SimulationInjectRequest, SimulationSettingOut, SimulationSettingUpdate
from app.services.audit import write_audit_log
from app.simulation.engine import get_or_create_sim_settings, inject_simulation_anomaly, run_simulation_tick


router = APIRouter(prefix="/simulation", tags=["Simulation Engine"])


@router.get("/settings", response_model=SimulationSettingOut)
async def get_simulation_settings(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_or_create_sim_settings(db)


@router.patch("/settings", response_model=SimulationSettingOut)
async def update_simulation_settings(
    payload: SimulationSettingUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    setting = await get_or_create_sim_settings(db)
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(setting, k, v)
    setting.updated_by = current_user.id

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="OPERATING_MODE_OR_SIM_UPDATED",
        entity_type="simulation_settings",
        entity_id="default",
        details=updates,
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(setting)
    return setting


@router.post("/tick")
async def trigger_simulation_tick(
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    return await run_simulation_tick(db)


@router.post("/inject")
async def trigger_manual_anomaly(
    payload: SimulationInjectRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    res = await inject_simulation_anomaly(
        db,
        anomaly_kind=payload.anomaly_kind,
        meter_id=payload.meter_id,
    )
    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="SIMULATION_ANOMALY_INJECTED",
        entity_type="simulation",
        entity_id=res.get("meter_code", ""),
        details=res,
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    return res
