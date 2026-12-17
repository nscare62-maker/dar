"""Dashboard KPIs and chart endpoints strictly filtered by operating mode."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user
from app.db.database import get_db
from app.db.models import Alert, AnomalyResult, Consumer, EnergyReading, Inspection, IoTDevice, Meter
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("")
async def get_dashboard(
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = await get_or_create_sim_settings(db)
    active_mode = mode or settings.operating_mode
    record_source = "simulation" if active_mode == "simulation" else "production"
    reading_source = "simulation" if active_mode == "simulation" else "iot"

    consumers = (
        await db.execute(select(Consumer).where(Consumer.record_source == record_source))
    ).scalars().all()
    meters = (
        await db.execute(select(Meter).where(Meter.record_source == record_source))
    ).scalars().all()
    anomalies = (
        await db.execute(
            select(AnomalyResult)
            .where(AnomalyResult.data_source == reading_source)
            .order_by(desc(AnomalyResult.detected_at))
        )
    ).scalars().all()
    alerts = (
        await db.execute(
            select(Alert)
            .where(Alert.data_source == reading_source)
            .order_by(desc(Alert.created_at))
        )
    ).scalars().all()
    inspections = (
        await db.execute(select(Inspection).where(Inspection.data_source == reading_source))
    ).scalars().all()
    readings = (
        await db.execute(
            select(EnergyReading)
            .where(EnergyReading.data_source == reading_source)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(600)
        )
    ).scalars().all()

    devices = []
    if active_mode == "iot":
        devices = (
            await db.execute(select(IoTDevice).where(IoTDevice.record_source == "production"))
        ).scalars().all()

    consumer_map = {c.id: c for c in consumers}
    meter_map = {m.id: m for m in meters}

    consumer_meters = [m for m in meters if m.meter_type == "consumer"]
    active_meters_count = sum(1 for m in meters if m.status in ("Online", "Warning"))
    offline_devices_count = (
        sum(1 for d in devices if d.status == "offline")
        if active_mode == "iot"
        else sum(1 for m in meters if m.status == "Offline")
    )

    # Energy calculation (only consumer meters so we don't double-count upstream feeders)
    consumer_meter_ids = {m.id for m in consumer_meters}
    consumer_readings = [r for r in readings if r.meter_id in consumer_meter_ids]
    total_energy_kwh = round(
        sum((r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)) for r in consumer_readings),
        2,
    )

    suspicious_cases = [
        a for a in anomalies
        if a.risk_category in ("Medium", "High", "Critical") and a.review_status != "Dismissed"
    ]
    pending_inspections = [
        i for i in inspections if i.inspection_status in ("Pending", "Assigned", "Under Investigation")
    ]

    # Time-series chart (hourly buckets over last 24h)
    anomaly_reading_ids = {a.reading_id: a for a in anomalies if a.reading_id is not None}
    hourly_buckets = defaultdict(lambda: {"normal_kwh": 0.0, "suspicious_kwh": 0.0, "total_kwh": 0.0, "power_w": 0.0, "count": 0})

    for r in reversed(consumer_readings):
        ts = r.recorded_at
        bucket_label = ts.strftime("%m-%d %H:00")
        kwh = r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)
        anom = anomaly_reading_ids.get(r.id)
        is_suspicious = anom is not None and anom.risk_category in ("Medium", "High", "Critical")
        hourly_buckets[bucket_label]["total_kwh"] += kwh
        hourly_buckets[bucket_label]["power_w"] += r.power_w
        hourly_buckets[bucket_label]["count"] += 1
        if is_suspicious:
            hourly_buckets[bucket_label]["suspicious_kwh"] += kwh
        else:
            hourly_buckets[bucket_label]["normal_kwh"] += kwh

    consumption_series = [
        {
            "label": label,
            "total_kwh": round(vals["total_kwh"], 3),
            "normal_kwh": round(vals["normal_kwh"], 3),
            "suspicious_kwh": round(vals["suspicious_kwh"], 3),
            "avg_power_w": round(vals["power_w"] / max(1, vals["count"]), 1),
            "measurement_type": "simulated" if active_mode == "simulation" else "measured",
        }
        for label, vals in list(hourly_buckets.items())[-24:]
    ]

    # Daily & Monthly series (7-day daily summary)
    daily_buckets = defaultdict(lambda: {"total_kwh": 0.0, "suspicious_cases": 0})
    for r in consumer_readings:
        day_label = r.recorded_at.strftime("%b %d")
        kwh = r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)
        daily_buckets[day_label]["total_kwh"] += kwh
    for a in suspicious_cases:
        day_label = a.detected_at.strftime("%b %d")
        if day_label in daily_buckets:
            daily_buckets[day_label]["suspicious_cases"] += 1

    daily_series = [
        {"day": k, "kwh": round(v["total_kwh"], 2), "anomalies": v["suspicious_cases"]}
        for k, v in daily_buckets.items()
    ]

    # Top consumers by energy usage
    usage_by_consumer = defaultdict(float)
    for r in consumer_readings:
        if r.consumer_id:
            kwh = r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)
            usage_by_consumer[r.consumer_id] += kwh

    top_consumers = []
    for cid, kwh_sum in sorted(usage_by_consumer.items(), key=lambda item: item[1], reverse=True)[:5]:
        c = consumer_map.get(cid)
        if c:
            top_consumers.append(
                {
                    "consumer_id": str(c.id),
                    "consumer_code": c.consumer_code,
                    "full_name": c.full_name,
                    "connection_type": c.connection_type,
                    "energy_kwh": round(kwh_sum, 2),
                }
            )

    # Energy consumption distribution by connection type
    dist_by_type = defaultdict(float)
    for r in consumer_readings:
        c = consumer_map.get(r.consumer_id) if r.consumer_id else None
        ctype = c.connection_type if c else "Unassigned"
        kwh = r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)
        dist_by_type[ctype] += kwh
    consumption_distribution = [
        {"category": k, "kwh": round(v, 2)} for k, v in dist_by_type.items()
    ]

    # Connectivity status breakdown
    connectivity = {"Online": 0, "Warning": 0, "Offline": 0, "Maintenance": 0}
    for m in meters:
        connectivity[m.status] = connectivity.get(m.status, 0) + 1

    recent_suspicious = []
    for a in suspicious_cases[:6]:
        m = meter_map.get(a.meter_id)
        c = consumer_map.get(a.consumer_id) if a.consumer_id else None
        recent_suspicious.append(
            {
                "id": str(a.id),
                "meter_id": str(a.meter_id),
                "meter_code": m.meter_code if m else "Unknown",
                "consumer_name": c.full_name if c else "Unassigned",
                "anomaly_type": a.anomaly_type,
                "risk_category": a.risk_category,
                "anomaly_score": a.anomaly_score,
                "review_status": a.review_status,
                "detected_at": a.detected_at.isoformat(),
            }
        )

    latest_alerts = []
    for al in alerts[:6]:
        m = meter_map.get(al.meter_id)
        latest_alerts.append(
            {
                "id": str(al.id),
                "meter_code": m.meter_code if m else "Unknown",
                "category": al.category,
                "priority": al.priority,
                "title": al.title,
                "is_read": al.is_read,
                "is_resolved": al.is_resolved,
                "created_at": al.created_at.isoformat(),
            }
        )

    return {
        "operating_mode": active_mode,
        "data_label": "Simulated Telemetry" if active_mode == "simulation" else "Live Hardware IoT Telemetry",
        "has_hardware_connectivity": (
            any(d.status == "active" and d.last_communication_at is not None for d in devices)
            if active_mode == "iot"
            else False
        ),
        "kpis": {
            "total_consumers": len(consumers),
            "active_smart_meters": active_meters_count,
            "total_smart_meters": len(meters),
            "total_energy_kwh": total_energy_kwh,
            "suspicious_usage_cases": len(suspicious_cases),
            "pending_inspections": len(pending_inspections),
            "offline_devices": offline_devices_count,
        },
        "consumption_series": consumption_series,
        "daily_series": daily_series,
        "top_consumers": top_consumers,
        "consumption_distribution": consumption_distribution,
        "connectivity_status": connectivity,
        "recent_suspicious": recent_suspicious,
        "latest_alerts": latest_alerts,
    }
