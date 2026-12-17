"""Advanced Analytics endpoint distinguishing measured, estimated, and simulated energy."""

from collections import defaultdict
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user
from app.db.database import get_db
from app.db.models import AnomalyResult, Consumer, EnergyReading, Meter
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("")
async def get_analytics(
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    period: str = Query(default="daily", pattern="^(daily|weekly|monthly|yearly)$"),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    reading_source = "simulation" if active_mode == "simulation" else "iot"
    record_source = "simulation" if active_mode == "simulation" else "production"

    consumers = (
        await db.execute(select(Consumer).where(Consumer.record_source == record_source))
    ).scalars().all()
    meters = (
        await db.execute(select(Meter).where(Meter.record_source == record_source))
    ).scalars().all()

    r_filters = [EnergyReading.data_source == reading_source]
    a_filters = [AnomalyResult.data_source == reading_source]
    if date_from:
        r_filters.append(EnergyReading.recorded_at >= date_from)
        a_filters.append(AnomalyResult.detected_at >= date_from)
    if date_to:
        r_filters.append(EnergyReading.recorded_at <= date_to)
        a_filters.append(AnomalyResult.detected_at <= date_to)

    readings = (
        await db.execute(select(EnergyReading).where(*r_filters).order_by(EnergyReading.recorded_at.asc()))
    ).scalars().all()
    anomalies = (
        await db.execute(select(AnomalyResult).where(*a_filters).order_by(desc(AnomalyResult.detected_at)))
    ).scalars().all()

    consumer_map = {c.id: c for c in consumers}
    meter_map = {m.id: m for m in meters}
    consumer_meters = {m.id for m in meters if m.meter_type == "consumer"}
    feeder_meters = {m.id for m in meters if m.meter_type == "feeder"}

    # Period aggregation (daily / weekly / monthly / yearly)
    period_buckets = defaultdict(lambda: {"energy_kwh": 0.0, "feeder_kwh": 0.0, "readings_count": 0})
    meter_totals = defaultdict(float)
    consumer_totals = defaultdict(float)
    hourly_peaks = defaultdict(lambda: {"total_kwh": 0.0, "count": 0})

    measured_or_simulated_label = "simulated" if active_mode == "simulation" else "measured"
    total_consumer_kwh = 0.0
    total_feeder_kwh = 0.0

    for r in readings:
        kwh = r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)
        ts = r.recorded_at
        if period == "daily":
            bucket = ts.strftime("%Y-%m-%d")
        elif period == "weekly":
            iso = ts.isocalendar()
            bucket = f"{iso.year}-W{iso.week:02d}"
        elif period == "monthly":
            bucket = ts.strftime("%Y-%m")
        else:
            bucket = ts.strftime("%Y")

        if r.meter_id in feeder_meters:
            total_feeder_kwh += kwh
            period_buckets[bucket]["feeder_kwh"] += kwh
        else:
            total_consumer_kwh += kwh
            period_buckets[bucket]["energy_kwh"] += kwh
            period_buckets[bucket]["readings_count"] += 1
            meter_totals[r.meter_id] += kwh
            if r.consumer_id:
                consumer_totals[r.consumer_id] += kwh
            hourly_peaks[ts.hour]["total_kwh"] += kwh
            hourly_peaks[ts.hour]["count"] += 1

    time_series = []
    for label, v in period_buckets.items():
        est_loss = max(0.0, round(v["feeder_kwh"] - v["energy_kwh"], 3)) if v["feeder_kwh"] > 0 else None
        time_series.append(
            {
                "period": label,
                "energy_kwh": round(v["energy_kwh"], 2),
                "feeder_kwh": round(v["feeder_kwh"], 2) if v["feeder_kwh"] > 0 else None,
                "estimated_loss_kwh": est_loss,
                "energy_type": measured_or_simulated_label,
            }
        )

    consumer_comparison = []
    for cid, total in sorted(consumer_totals.items(), key=lambda x: x[1], reverse=True):
        c = consumer_map.get(cid)
        if c:
            consumer_comparison.append(
                {
                    "consumer_code": c.consumer_code,
                    "name": c.full_name,
                    "connection_type": c.connection_type,
                    "energy_kwh": round(total, 2),
                }
            )

    meter_comparison = []
    for mid, total in sorted(meter_totals.items(), key=lambda x: x[1], reverse=True):
        m = meter_map.get(mid)
        if m:
            meter_comparison.append(
                {
                    "meter_code": m.meter_code,
                    "status": m.status,
                    "energy_kwh": round(total, 2),
                }
            )

    # Anomaly trends & normal vs suspicious pattern distribution
    trend_buckets = defaultdict(lambda: {"Normal": 0, "Low": 0, "Medium": 0, "High": 0, "Critical": 0})
    for a in anomalies:
        day = a.detected_at.strftime("%Y-%m-%d")
        trend_buckets[day][a.risk_category] = trend_buckets[day].get(a.risk_category, 0) + 1

    anomaly_trends = [
        {"date": d, **counts} for d, counts in sorted(trend_buckets.items())
    ]

    suspicious_reading_count = sum(1 for a in anomalies if a.risk_category in ("Medium", "High", "Critical"))
    total_consumer_readings = sum(1 for r in readings if r.meter_id in consumer_meters or r.meter_id not in feeder_meters)
    normal_count = max(0, total_consumer_readings - suspicious_reading_count)

    peak_hours = [
        {
            "hour": f"{h:02d}:00",
            "avg_kwh": round(hourly_peaks[h]["total_kwh"] / max(1, hourly_peaks[h]["count"]), 3),
        }
        for h in range(24)
    ]

    has_feeder_inputs = total_feeder_kwh > 0
    estimated_loss_kwh = round(max(0.0, total_feeder_kwh - total_consumer_kwh), 2) if has_feeder_inputs else None
    estimated_loss_pct = (
        round((estimated_loss_kwh / total_feeder_kwh) * 100.0, 2)
        if (has_feeder_inputs and total_feeder_kwh > 0 and estimated_loss_kwh is not None)
        else None
    )

    return {
        "operating_mode": active_mode,
        "period": period,
        "energy_classification": measured_or_simulated_label,
        "summary": {
            "total_energy_kwh": round(total_consumer_kwh, 2),
            "energy_source_note": (
                "Simulated Energy (Simulation Engine)"
                if active_mode == "simulation"
                else "Measured Hardware Energy (ESP32 + PZEM-004T)"
            ),
            "has_feeder_inputs": has_feeder_inputs,
            "total_feeder_kwh": round(total_feeder_kwh, 2) if has_feeder_inputs else None,
            "estimated_loss_kwh": estimated_loss_kwh,
            "estimated_loss_percent": estimated_loss_pct,
            "estimated_loss_note": (
                "Estimated upstream-to-downstream discrepancy based on available feeder inputs"
                if has_feeder_inputs
                else "Upstream feeder meter measurements not configured; energy loss estimate unavailable."
            ),
        },
        "time_series": time_series,
        "consumer_comparison": consumer_comparison[:12],
        "meter_comparison": meter_comparison[:12],
        "anomaly_trends": anomaly_trends,
        "peak_hours": peak_hours,
        "pattern_distribution": [
            {"name": "Normal Pattern", "value": normal_count},
            {"name": "Low Indicator", "value": sum(1 for a in anomalies if a.risk_category == "Low")},
            {"name": "Medium/High/Critical Indicator", "value": suspicious_reading_count},
        ],
    }
