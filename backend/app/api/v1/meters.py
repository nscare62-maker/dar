"""Smart Meter management, measurement history, coordinate updates, and communication tracking."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles, sanitize_text
from app.db.database import get_db
from app.db.models import AnomalyResult, Consumer, EnergyReading, Meter
from app.schemas.meter import MeterCoordinatesUpdate, MeterCreate, MeterOut, MeterUpdate
from app.services.audit import write_audit_log
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/meters", tags=["Smart Meters"])


async def _serialize_meter(db: AsyncSession, m: Meter) -> MeterOut:
    c = None
    if m.consumer_id:
        c = (await db.execute(select(Consumer).where(Consumer.id == m.consumer_id))).scalar_one_or_none()
    latest_anom = (
        await db.execute(
            select(AnomalyResult)
            .where(AnomalyResult.meter_id == m.id)
            .order_by(desc(AnomalyResult.detected_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    return MeterOut(
        id=m.id,
        meter_code=m.meter_code,
        consumer_id=m.consumer_id,
        consumer_name=c.full_name if c else None,
        consumer_code=c.consumer_code if c else None,
        feeder_id=m.feeder_id,
        meter_type=m.meter_type,
        status=m.status,
        firmware_version=m.firmware_version,
        location_label=m.location_label,
        latitude=m.latitude,
        longitude=m.longitude,
        last_communication_at=m.last_communication_at,
        communication_failures=m.communication_failures,
        missing_readings_count=m.missing_readings_count,
        record_source=m.record_source,
        latest_risk_category=latest_anom.risk_category if latest_anom else "Normal",
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


@router.get("")
async def list_meters(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    record_source = "simulation" if active_mode == "simulation" else "production"

    filters = [Meter.record_source == record_source]
    if search:
        s = f"%{sanitize_text(search, 100)}%"
        filters.append(or_(Meter.meter_code.ilike(s), Meter.location_label.ilike(s)))
    if status_filter:
        filters.append(Meter.status == status_filter)

    total = (await db.execute(select(func.count(Meter.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(select(Meter).where(*filters).order_by(Meter.meter_code.asc()).limit(limit).offset(offset))
    ).scalars().all()
    items = [await _serialize_meter(db, m) for m in rows]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=MeterOut, status_code=status.HTTP_201_CREATED)
async def create_meter(
    payload: MeterCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    dup = (await db.execute(select(Meter).where(Meter.meter_code == payload.meter_code))).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=409, detail=f"Meter '{payload.meter_code}' already exists.")

    sim_settings = await get_or_create_sim_settings(db)
    source = payload.record_source or ("simulation" if sim_settings.operating_mode == "simulation" else "production")

    meter = Meter(
        meter_code=payload.meter_code,
        consumer_id=payload.consumer_id,
        feeder_id=payload.feeder_id,
        meter_type=payload.meter_type,
        status=payload.status,
        firmware_version=payload.firmware_version,
        location_label=payload.location_label,
        latitude=payload.latitude,
        longitude=payload.longitude,
        record_source=source,
    )
    db.add(meter)
    await db.flush()

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="METER_REGISTERED",
        entity_type="meter",
        entity_id=str(meter.id),
        details={"meter_code": meter.meter_code},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(meter)
    return await _serialize_meter(db, meter)


@router.get("/{meter_id}")
async def get_meter_detail(
    meter_id: uuid.UUID,
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    m = (await db.execute(select(Meter).where(Meter.id == meter_id))).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Meter not found.")

    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    reading_source = "simulation" if active_mode == "simulation" else "iot"

    readings = (
        await db.execute(
            select(EnergyReading)
            .where(EnergyReading.meter_id == m.id, EnergyReading.data_source == reading_source)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(120)
        )
    ).scalars().all()
    anomalies = (
        await db.execute(
            select(AnomalyResult)
            .where(AnomalyResult.meter_id == m.id, AnomalyResult.data_source == reading_source)
            .order_by(desc(AnomalyResult.detected_at))
            .limit(30)
        )
    ).scalars().all()

    return {
        "meter": await _serialize_meter(db, m),
        "readings": [
            {
                "id": str(r.id),
                "voltage": r.voltage,
                "current_amp": r.current_amp,
                "power_w": r.power_w,
                "energy_kwh": r.energy_kwh,
                "interval_kwh": r.interval_kwh,
                "power_factor": r.power_factor,
                "frequency_hz": r.frequency_hz,
                "feeder_energy_kwh": r.feeder_energy_kwh,
                "data_source": r.data_source,
                "measurement_type": r.measurement_type,
                "recorded_at": r.recorded_at.isoformat(),
            }
            for r in reversed(readings)
        ],
        "anomalies": [
            {
                "id": str(a.id),
                "anomaly_score": a.anomaly_score,
                "risk_category": a.risk_category,
                "anomaly_type": a.anomaly_type,
                "detection_reason": a.detection_reason,
                "review_status": a.review_status,
                "detected_at": a.detected_at.isoformat(),
            }
            for a in anomalies
        ],
    }


@router.patch("/{meter_id}", response_model=MeterOut)
async def update_meter(
    meter_id: uuid.UUID,
    payload: MeterUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    m = (await db.execute(select(Meter).where(Meter.id == meter_id))).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Meter not found.")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(m, k, sanitize_text(v, 200) if isinstance(v, str) else v)

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="METER_UPDATED",
        entity_type="meter",
        entity_id=str(m.id),
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(m)
    return await _serialize_meter(db, m)


@router.put("/{meter_id}/coordinates", response_model=MeterOut)
async def update_meter_coordinates(
    meter_id: uuid.UUID,
    payload: MeterCoordinatesUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    """Authorized users explicitly configure verified latitude/longitude for Map View."""
    m = (await db.execute(select(Meter).where(Meter.id == meter_id))).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Meter not found.")

    m.latitude = round(payload.latitude, 6)
    m.longitude = round(payload.longitude, 6)
    if payload.location_label is not None:
        m.location_label = sanitize_text(payload.location_label, 200)

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="METER_COORDINATES_SET",
        entity_type="meter",
        entity_id=str(m.id),
        details={"latitude": m.latitude, "longitude": m.longitude},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(m)
    return await _serialize_meter(db, m)
