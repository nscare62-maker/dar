"""Unified reading ingestion -> ML scoring -> anomaly & alert pipeline."""

import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Alert, AnomalyResult, EnergyReading, Meter
from app.ml.detector import DetectionOutcome, detector_singleton
from app.ml.features import extract_features_for_reading
from app.services.firebase_sync import sync_document_to_firestore, sync_live_telemetry_to_rtdb


def risk_to_alert_priority(risk: str) -> str:
    if risk in ("Critical", "High", "Medium", "Low"):
        return risk
    return "Low"


def anomaly_type_to_alert_category(anomaly_type: str) -> str:
    lower = anomaly_type.lower()
    if "feeder" in lower or "mismatch" in lower:
        return "Feeder and consumer energy mismatch"
    if "drop" in lower or "bypass" in lower or "tamper" in lower:
        return "Possible meter tampering indicator"
    if "communication" in lower or "offline" in lower or "telemetry" in lower:
        return "Communication failure"
    if "surge" in lower or "high" in lower:
        return "High energy usage"
    return "Abnormal consumption"


async def process_and_store_reading(
    db: AsyncSession,
    *,
    meter: Meter,
    voltage: float,
    current_amp: float,
    power_w: float,
    energy_kwh: float,
    interval_kwh: Optional[float] = None,
    power_factor: Optional[float] = None,
    frequency_hz: Optional[float] = None,
    feeder_energy_kwh: Optional[float] = None,
    data_source: str,
    measurement_type: str,
    iot_device_id: Optional[uuid.UUID] = None,
    recorded_at: Optional[datetime] = None,
    create_alerts: bool = True,
) -> Tuple[EnergyReading, Optional[AnomalyResult], Optional[Alert], DetectionOutcome]:
    """
    Persist a reading, extract rolling historical features, score it with IsolationForest
    or statistical baseline, and emit non-accusatory anomaly indicators & alerts.
    """
    ts = recorded_at or datetime.now(timezone.utc)

    # Fetch recent historical readings for this meter + data_source
    hist_stmt = (
        select(EnergyReading)
        .where(EnergyReading.meter_id == meter.id, EnergyReading.data_source == data_source)
        .order_by(desc(EnergyReading.recorded_at))
        .limit(30)
    )
    recent = (await db.execute(hist_stmt)).scalars().all()
    recent_chronological = list(reversed(recent))

    # Derive interval_kwh from cumulative delta if not explicitly supplied
    if interval_kwh is None:
        if recent_chronological:
            prev_cum = recent_chronological[-1].energy_kwh
            delta = energy_kwh - prev_cum
            interval_kwh = round(delta, 4) if delta >= 0 else round(max(0.0, power_w / 1000.0), 4)
        else:
            interval_kwh = round(max(0.0, power_w / 1000.0), 4)

    historical_vals = [
        (r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0))
        for r in recent_chronological
    ]

    # Look up upstream feeder latest interval reading if feeder_energy_kwh not supplied
    resolved_feeder_kwh = feeder_energy_kwh
    if resolved_feeder_kwh is None and meter.feeder_id is not None:
        feeder_stmt = (
            select(EnergyReading)
            .where(EnergyReading.meter_id == meter.feeder_id, EnergyReading.data_source == data_source)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(1)
        )
        feeder_reading = (await db.execute(feeder_stmt)).scalar_one_or_none()
        if feeder_reading is not None:
            # Estimate feeder share when comparing against individual downstream node
            downstream_count_res = await db.execute(
                select(Meter.id).where(Meter.feeder_id == meter.feeder_id, Meter.record_source == meter.record_source)
            )
            downstream_count = max(1, len(downstream_count_res.all()))
            feeder_interval = (
                feeder_reading.interval_kwh
                if feeder_reading.interval_kwh is not None
                else max(0.0, feeder_reading.power_w / 1000.0)
            )
            resolved_feeder_kwh = round(feeder_interval / downstream_count, 4)

    reading = EnergyReading(
        meter_id=meter.id,
        consumer_id=meter.consumer_id,
        iot_device_id=iot_device_id,
        voltage=round(float(voltage), 3),
        current_amp=round(float(current_amp), 3),
        power_w=round(float(power_w), 3),
        energy_kwh=round(float(energy_kwh), 4),
        interval_kwh=round(float(interval_kwh), 4),
        power_factor=round(float(power_factor), 3) if power_factor is not None else None,
        frequency_hz=round(float(frequency_hz), 2) if frequency_hz is not None else None,
        feeder_energy_kwh=resolved_feeder_kwh,
        data_source=data_source,
        measurement_type=measurement_type,
        recorded_at=ts,
    )
    db.add(reading)
    await db.flush()

    # Update meter heartbeat and status
    meter.last_communication_at = ts
    if meter.status == "Offline":
        meter.status = "Online"

    features = extract_features_for_reading(
        current_energy_kwh=float(interval_kwh),
        historical_kwh=historical_vals,
        recorded_at=ts,
        comm_status=meter.status,
        feeder_energy_kwh=resolved_feeder_kwh,
        voltage=voltage,
        current_amp=current_amp,
        power_w=power_w,
    )
    outcome = detector_singleton.predict(features)

    anomaly_row: Optional[AnomalyResult] = None
    alert_row: Optional[Alert] = None

    if meter.meter_type != "feeder" and outcome.risk_category in ("Low", "Medium", "High", "Critical"):
        anomaly_row = AnomalyResult(
            meter_id=meter.id,
            consumer_id=meter.consumer_id,
            reading_id=reading.id,
            anomaly_score=outcome.anomaly_score,
            risk_category=outcome.risk_category,
            anomaly_type=outcome.anomaly_type,
            detection_reason=outcome.detection_reason,
            recommended_action=outcome.recommended_action,
            review_status="Pending",
            inference_mode=outcome.inference_mode,
            model_version=outcome.model_version,
            feature_snapshot=features,
            data_source=data_source,
            detected_at=ts,
        )
        db.add(anomaly_row)
        await db.flush()

        if outcome.risk_category in ("High", "Critical") and meter.status == "Online":
            meter.status = "Warning"

        if create_alerts and outcome.risk_category in ("Medium", "High", "Critical"):
            category = anomaly_type_to_alert_category(outcome.anomaly_type)
            priority = risk_to_alert_priority(outcome.risk_category)
            alert_row = Alert(
                meter_id=meter.id,
                consumer_id=meter.consumer_id,
                anomaly_id=anomaly_row.id,
                category=category,
                priority=priority,
                title=f"{outcome.risk_category} Risk Indicator: {outcome.anomaly_type} ({meter.meter_code})",
                message=(
                    f"{outcome.detection_reason}. Indicator score: {outcome.anomaly_score:.2f}. "
                    "Investigation required before any enforcement action."
                ),
                data_source=data_source,
            )
            db.add(alert_row)

    # Mirror live telemetry, anomalies, and alerts to Cloud Firestore & RTDB when configured
    reading_payload = {
        "meter_id": str(meter.id),
        "meter_code": meter.meter_code,
        "voltage": reading.voltage,
        "current_amp": reading.current_amp,
        "power_w": reading.power_w,
        "energy_kwh": reading.energy_kwh,
        "interval_kwh": reading.interval_kwh,
        "data_source": data_source,
        "measurement_type": measurement_type,
        "recorded_at": ts,
    }
    await sync_document_to_firestore("energy_readings", str(reading.id), reading_payload)
    await sync_live_telemetry_to_rtdb(meter.meter_code, reading_payload)
    if anomaly_row is not None:
        await sync_document_to_firestore(
            "anomaly_results",
            str(anomaly_row.id),
            {
                "meter_id": str(meter.id),
                "risk_category": anomaly_row.risk_category,
                "anomaly_score": anomaly_row.anomaly_score,
                "anomaly_type": anomaly_row.anomaly_type,
                "data_source": data_source,
                "detected_at": ts,
            },
        )
    if alert_row is not None:
        await sync_document_to_firestore(
            "alerts",
            str(alert_row.id),
            {
                "meter_id": str(meter.id),
                "priority": alert_row.priority,
                "category": alert_row.category,
                "title": alert_row.title,
                "is_resolved": False,
                "data_source": data_source,
                "created_at": ts,
            },
        )

    return reading, anomaly_row, alert_row, outcome
