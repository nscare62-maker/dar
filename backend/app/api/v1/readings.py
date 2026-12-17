"""Live & historical energy readings API strictly filtered by operating mode."""

import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, sanitize_text
from app.db.database import get_db
from app.db.models import Consumer, EnergyReading, Meter
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/readings", tags=["Energy Readings"])


@router.get("")
async def list_readings(
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    meter_id: Optional[uuid.UUID] = Query(default=None),
    search: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    reading_source = "simulation" if active_mode == "simulation" else "iot"
    record_source = "simulation" if active_mode == "simulation" else "production"

    meters = (
        await db.execute(select(Meter).where(Meter.record_source == record_source))
    ).scalars().all()
    consumers = (
        await db.execute(select(Consumer).where(Consumer.record_source == record_source))
    ).scalars().all()
    meter_map = {m.id: m for m in meters}
    consumer_map = {c.id: c for c in consumers}

    filters = [EnergyReading.data_source == reading_source]
    if meter_id:
        filters.append(EnergyReading.meter_id == meter_id)
    if date_from:
        filters.append(EnergyReading.recorded_at >= date_from)
    if date_to:
        filters.append(EnergyReading.recorded_at <= date_to)

    if search:
        s = sanitize_text(search, 80).lower()
        matched_meter_ids = [
            m.id
            for m in meters
            if s in m.meter_code.lower()
            or (m.consumer_id in consumer_map and s in consumer_map[m.consumer_id].full_name.lower())
            or (m.consumer_id in consumer_map and s in consumer_map[m.consumer_id].consumer_code.lower())
        ]
        if not matched_meter_ids:
            return {"items": [], "total": 0, "limit": limit, "offset": offset, "operating_mode": active_mode}
        filters.append(EnergyReading.meter_id.in_(matched_meter_ids))

    total = (await db.execute(select(func.count(EnergyReading.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(EnergyReading)
            .where(*filters)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    items = []
    for r in rows:
        m = meter_map.get(r.meter_id)
        c = consumer_map.get(r.consumer_id) if r.consumer_id else None
        items.append(
            {
                "id": str(r.id),
                "meter_id": str(r.meter_id),
                "meter_code": m.meter_code if m else "Unknown",
                "meter_type": m.meter_type if m else "consumer",
                "consumer_id": str(r.consumer_id) if r.consumer_id else None,
                "consumer_code": c.consumer_code if c else None,
                "consumer_name": c.full_name if c else ("Upstream Feeder" if (m and m.meter_type == "feeder") else "Unassigned"),
                "voltage": r.voltage,
                "current_amp": r.current_amp,
                "power_w": r.power_w,
                "energy_kwh": r.energy_kwh,
                "interval_kwh": r.interval_kwh,
                "power_factor": r.power_factor,
                "frequency_hz": r.frequency_hz,
                "feeder_energy_kwh": r.feeder_energy_kwh,
                "connection_status": m.status if m else "Offline",
                "last_communication_at": m.last_communication_at.isoformat() if (m and m.last_communication_at) else None,
                "data_source": r.data_source,
                "measurement_type": r.measurement_type,
                "recorded_at": r.recorded_at.isoformat(),
            }
        )

    # Also expose latest snapshot per meter for live table view
    latest_per_meter = []
    seen_meters = set()
    for item in items:
        if item["meter_id"] not in seen_meters:
            seen_meters.add(item["meter_id"])
            latest_per_meter.append(item)

    return {
        "operating_mode": active_mode,
        "items": items,
        "latest_by_meter": latest_per_meter,
        "total": total,
        "limit": limit,
        "offset": offset,
    }
