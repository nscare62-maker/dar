"""Consumer CRUD + consumption history, alerts, and associated meter routes."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles, sanitize_text
from app.db.database import get_db
from app.db.models import Alert, AnomalyResult, Consumer, EnergyReading, Meter
from app.schemas.consumer import ConsumerCreate, ConsumerOut, ConsumerUpdate
from app.services.audit import write_audit_log
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/consumers", tags=["Consumers"])


async def _serialize_consumer(db: AsyncSession, c: Consumer) -> ConsumerOut:
    m = (await db.execute(select(Meter).where(Meter.consumer_id == c.id).limit(1))).scalar_one_or_none()
    return ConsumerOut(
        id=c.id,
        consumer_code=c.consumer_code,
        full_name=c.full_name,
        email=c.email,
        address=c.address,
        contact_number=c.contact_number,
        connection_type=c.connection_type,
        tariff_category=c.tariff_category,
        registration_date=c.registration_date,
        account_status=c.account_status,
        record_source=c.record_source,
        meter_id=m.id if m else None,
        meter_code=m.meter_code if m else None,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


@router.get("")
async def list_consumers(
    search: Optional[str] = Query(default=None),
    connection_type: Optional[str] = Query(default=None),
    account_status: Optional[str] = Query(default=None),
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    record_source = "simulation" if active_mode == "simulation" else "production"

    filters = [Consumer.record_source == record_source]
    if search:
        s = f"%{sanitize_text(search, 100)}%"
        filters.append(
            or_(
                Consumer.consumer_code.ilike(s),
                Consumer.full_name.ilike(s),
                Consumer.email.ilike(s),
                Consumer.address.ilike(s),
            )
        )
    if connection_type:
        filters.append(Consumer.connection_type == connection_type)
    if account_status:
        filters.append(Consumer.account_status == account_status)

    total = (await db.execute(select(func.count(Consumer.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(Consumer).where(*filters).order_by(Consumer.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    items = [await _serialize_consumer(db, c) for c in rows]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=ConsumerOut, status_code=status.HTTP_201_CREATED)
async def create_consumer(
    payload: ConsumerCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    dup = (await db.execute(select(Consumer).where(Consumer.consumer_code == payload.consumer_code))).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=409, detail=f"Consumer code '{payload.consumer_code}' already exists.")

    sim_settings = await get_or_create_sim_settings(db)
    source = payload.record_source or ("simulation" if sim_settings.operating_mode == "simulation" else "production")

    consumer = Consumer(
        consumer_code=payload.consumer_code,
        full_name=payload.full_name,
        email=str(payload.email).lower(),
        address=payload.address,
        contact_number=payload.contact_number,
        connection_type=payload.connection_type,
        tariff_category=payload.tariff_category,
        account_status=payload.account_status,
        record_source=source,
    )
    if payload.registration_date:
        consumer.registration_date = payload.registration_date
    db.add(consumer)
    await db.flush()

    if payload.meter_id:
        meter = (await db.execute(select(Meter).where(Meter.id == payload.meter_id))).scalar_one_or_none()
        if meter:
            meter.consumer_id = consumer.id

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="CONSUMER_CREATED",
        entity_type="consumer",
        entity_id=str(consumer.id),
        details={"consumer_code": consumer.consumer_code},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(consumer)
    return await _serialize_consumer(db, consumer)


@router.get("/{consumer_id}")
async def get_consumer_detail(
    consumer_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    c = (await db.execute(select(Consumer).where(Consumer.id == consumer_id))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Consumer not found.")

    meters = (await db.execute(select(Meter).where(Meter.consumer_id == c.id))).scalars().all()
    readings = (
        await db.execute(
            select(EnergyReading)
            .where(EnergyReading.consumer_id == c.id)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(100)
        )
    ).scalars().all()
    alerts = (
        await db.execute(
            select(Alert).where(Alert.consumer_id == c.id).order_by(desc(Alert.created_at)).limit(30)
        )
    ).scalars().all()
    anomalies = (
        await db.execute(
            select(AnomalyResult).where(AnomalyResult.consumer_id == c.id).order_by(desc(AnomalyResult.detected_at)).limit(30)
        )
    ).scalars().all()

    return {
        "consumer": await _serialize_consumer(db, c),
        "meters": [
            {
                "id": str(m.id),
                "meter_code": m.meter_code,
                "status": m.status,
                "firmware_version": m.firmware_version,
                "last_communication_at": m.last_communication_at.isoformat() if m.last_communication_at else None,
            }
            for m in meters
        ],
        "readings": [
            {
                "id": str(r.id),
                "voltage": r.voltage,
                "current_amp": r.current_amp,
                "power_w": r.power_w,
                "energy_kwh": r.energy_kwh,
                "interval_kwh": r.interval_kwh,
                "data_source": r.data_source,
                "measurement_type": r.measurement_type,
                "recorded_at": r.recorded_at.isoformat(),
            }
            for r in reversed(readings)
        ],
        "alerts": [
            {
                "id": str(a.id),
                "category": a.category,
                "priority": a.priority,
                "title": a.title,
                "is_resolved": a.is_resolved,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ],
        "anomalies": [
            {
                "id": str(an.id),
                "anomaly_type": an.anomaly_type,
                "risk_category": an.risk_category,
                "anomaly_score": an.anomaly_score,
                "review_status": an.review_status,
                "detected_at": an.detected_at.isoformat(),
            }
            for an in anomalies
        ],
    }


@router.patch("/{consumer_id}", response_model=ConsumerOut)
async def update_consumer(
    consumer_id: uuid.UUID,
    payload: ConsumerUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    c = (await db.execute(select(Consumer).where(Consumer.id == consumer_id))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Consumer not found.")

    update_data = payload.model_dump(exclude_unset=True)
    meter_id = update_data.pop("meter_id", None)
    for k, v in update_data.items():
        if v is not None:
            setattr(c, k, sanitize_text(v, 400) if isinstance(v, str) else v)

    if meter_id is not None:
        meter = (await db.execute(select(Meter).where(Meter.id == meter_id))).scalar_one_or_none()
        if meter:
            meter.consumer_id = c.id

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="CONSUMER_UPDATED",
        entity_type="consumer",
        entity_id=str(c.id),
        details=list(update_data.keys()) if isinstance(update_data, dict) else {},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(c)
    return await _serialize_consumer(db, c)


@router.delete("/{consumer_id}")
async def deactivate_or_delete_consumer(
    consumer_id: uuid.UUID,
    hard_delete: bool = Query(default=False),
    request: Request = None,
    current_user: AuthenticatedUser = Depends(require_roles("Admin")),
    db: AsyncSession = Depends(get_db),
):
    c = (await db.execute(select(Consumer).where(Consumer.id == consumer_id))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Consumer not found.")

    if hard_delete:
        await db.delete(c)
        action = "CONSUMER_DELETED"
    else:
        c.account_status = "Deactivated"
        action = "CONSUMER_DEACTIVATED"

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action=action,
        entity_type="consumer",
        entity_id=str(consumer_id),
        ip_address=request.client.host if request and request.client else "",
    )
    await db.commit()
    return {"message": f"Consumer {action.lower().replace('_', ' ')}.", "id": str(consumer_id)}
