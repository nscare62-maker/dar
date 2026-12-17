"""AI Anomaly Detection investigation routes and ML training/prediction APIs."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles, sanitize_text
from app.db.database import get_db
from app.db.models import AnomalyResult, Consumer, EnergyReading, Inspection, Meter
from app.ml.detector import detector_singleton
from app.ml.features import extract_features_for_reading
from app.ml.trainer import train_detector_from_db
from app.schemas.anomaly import AnomalyOut, AnomalyUpdate, MLModelStatus, MLPredictRequest, MLTrainRequest
from app.services.audit import write_audit_log
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/anomalies", tags=["AI Anomaly Detection"])


async def _serialize_anomaly(db: AsyncSession, a: AnomalyResult) -> AnomalyOut:
    m = (await db.execute(select(Meter).where(Meter.id == a.meter_id))).scalar_one_or_none()
    c = (
        (await db.execute(select(Consumer).where(Consumer.id == a.consumer_id))).scalar_one_or_none()
        if a.consumer_id
        else None
    )
    return AnomalyOut(
        id=a.id,
        meter_id=a.meter_id,
        meter_code=m.meter_code if m else None,
        consumer_id=a.consumer_id,
        consumer_code=c.consumer_code if c else None,
        consumer_name=c.full_name if c else None,
        reading_id=a.reading_id,
        anomaly_score=a.anomaly_score,
        risk_category=a.risk_category,
        anomaly_type=a.anomaly_type,
        detection_reason=a.detection_reason,
        recommended_action=a.recommended_action,
        review_status=a.review_status,
        investigation_notes=a.investigation_notes,
        inference_mode=a.inference_mode,
        model_version=a.model_version,
        feature_snapshot=a.feature_snapshot or {},
        data_source=a.data_source,
        detected_at=a.detected_at,
    )


@router.get("/ml/status", response_model=MLModelStatus)
async def get_ml_status(current_user: AuthenticatedUser = Depends(get_current_user)):
    return MLModelStatus(**detector_singleton.status_summary())


@router.post("/ml/train")
async def train_ml_model(
    payload: MLTrainRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    try:
        meta = await train_detector_from_db(
            db,
            mode=payload.mode,
            contamination=payload.contamination,
            include_random_forest=payload.include_random_forest,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="ML_MODEL_TRAINED",
        entity_type="ml_model",
        entity_id=meta.get("model_version", ""),
        details=meta,
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    return {"message": "Anomaly detection model trained and persisted.", "metadata": meta}


@router.post("/ml/predict")
async def predict_anomaly(
    payload: MLPredictRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    meter = (await db.execute(select(Meter).where(Meter.id == payload.meter_id))).scalar_one_or_none()
    if not meter:
        raise HTTPException(status_code=404, detail="Meter not found.")

    hist_rows = (
        await db.execute(
            select(EnergyReading)
            .where(EnergyReading.meter_id == meter.id)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(24)
        )
    ).scalars().all()
    hist = [
        (r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0))
        for r in reversed(hist_rows)
    ]
    if not hist and payload.previous_energy_kwh is not None:
        hist = [payload.previous_energy_kwh]

    ts = payload.recorded_at or datetime.now(timezone.utc)
    features = extract_features_for_reading(
        current_energy_kwh=payload.current_energy_kwh,
        historical_kwh=hist,
        recorded_at=ts,
        comm_status=payload.communication_status,
        feeder_energy_kwh=payload.feeder_energy_kwh,
        voltage=payload.voltage,
        current_amp=payload.current_amp,
        power_w=payload.power_w,
    )
    outcome = detector_singleton.predict(features)
    return {
        "meter_id": str(meter.id),
        "meter_code": meter.meter_code,
        "consumer_id": str(meter.consumer_id) if meter.consumer_id else None,
        "anomaly_score": outcome.anomaly_score,
        "risk_category": outcome.risk_category,
        "anomaly_type": outcome.anomaly_type,
        "detection_reason": outcome.detection_reason,
        "recommended_action": outcome.recommended_action,
        "inference_mode": outcome.inference_mode,
        "model_version": outcome.model_version,
        "is_ml_trained": outcome.is_ml_trained,
        "features": features,
        "disclaimer": "Investigation indicator only; never proves electricity theft without field inspection.",
    }


@router.get("")
async def list_anomalies(
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    risk_category: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    reading_source = "simulation" if active_mode == "simulation" else "iot"

    filters = [AnomalyResult.data_source == reading_source]
    if risk_category:
        filters.append(AnomalyResult.risk_category == risk_category)
    if review_status:
        filters.append(AnomalyResult.review_status == review_status)

    all_matching = (
        await db.execute(
            select(AnomalyResult).where(*filters).order_by(desc(AnomalyResult.detected_at))
        )
    ).scalars().all()

    serialized = [await _serialize_anomaly(db, a) for a in all_matching]
    if search:
        s = sanitize_text(search, 100).lower()
        serialized = [
            item
            for item in serialized
            if s in (item.meter_code or "").lower()
            or s in (item.consumer_name or "").lower()
            or s in item.anomaly_type.lower()
            or s in item.detection_reason.lower()
        ]

    # Summary counts for the active mode
    all_mode_rows = (
        await db.execute(select(AnomalyResult).where(AnomalyResult.data_source == reading_source))
    ).scalars().all()
    summary = {
        "total_detected": len(all_mode_rows),
        "high_risk": sum(1 for a in all_mode_rows if a.risk_category in ("High", "Critical")),
        "medium_risk": sum(1 for a in all_mode_rows if a.risk_category == "Medium"),
        "resolved": sum(1 for a in all_mode_rows if a.review_status == "Resolved"),
        "pending": sum(1 for a in all_mode_rows if a.review_status in ("Pending", "Under Review", "Assigned")),
    }

    total = len(serialized)
    return {
        "operating_mode": active_mode,
        "summary": summary,
        "items": serialized[offset : offset + limit],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{anomaly_id}")
async def get_anomaly_detail(
    anomaly_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = (await db.execute(select(AnomalyResult).where(AnomalyResult.id == anomaly_id))).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Anomaly case not found.")

    item = await _serialize_anomaly(db, a)
    readings = (
        await db.execute(
            select(EnergyReading)
            .where(EnergyReading.meter_id == a.meter_id, EnergyReading.data_source == a.data_source)
            .order_by(desc(EnergyReading.recorded_at))
            .limit(48)
        )
    ).scalars().all()
    trigger_reading = (
        (await db.execute(select(EnergyReading).where(EnergyReading.id == a.reading_id))).scalar_one_or_none()
        if a.reading_id
        else None
    )
    inspections = (
        await db.execute(select(Inspection).where(Inspection.anomaly_id == a.id).order_by(desc(Inspection.created_at)))
    ).scalars().all()

    return {
        "anomaly": item,
        "trigger_reading": {
            "voltage": trigger_reading.voltage,
            "current_amp": trigger_reading.current_amp,
            "power_w": trigger_reading.power_w,
            "energy_kwh": trigger_reading.energy_kwh,
            "interval_kwh": trigger_reading.interval_kwh,
            "power_factor": trigger_reading.power_factor,
            "feeder_energy_kwh": trigger_reading.feeder_energy_kwh,
            "recorded_at": trigger_reading.recorded_at.isoformat(),
        }
        if trigger_reading
        else None,
        "historical_consumption": [
            {
                "recorded_at": r.recorded_at.isoformat(),
                "interval_kwh": r.interval_kwh,
                "power_w": r.power_w,
                "voltage": r.voltage,
            }
            for r in reversed(readings)
        ],
        "linked_inspections": [
            {
                "id": str(i.id),
                "case_code": i.case_code,
                "inspection_status": i.inspection_status,
                "assigned_inspector_name": i.assigned_inspector_name,
                "inspection_date": i.inspection_date.isoformat(),
            }
            for i in inspections
        ],
    }


@router.patch("/{anomaly_id}", response_model=AnomalyOut)
async def update_anomaly_case(
    anomaly_id: uuid.UUID,
    payload: AnomalyUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator", "Inspector")),
    db: AsyncSession = Depends(get_db),
):
    a = (await db.execute(select(AnomalyResult).where(AnomalyResult.id == anomaly_id))).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Anomaly case not found.")

    if payload.review_status is not None:
        a.review_status = payload.review_status
    notes = payload.clean_notes()
    if notes is not None:
        a.investigation_notes = notes

    # Optionally create or update linked inspection if inspector assigned
    if payload.assigned_inspector_name or payload.assigned_inspector_id:
        existing_insp = (
            await db.execute(select(Inspection).where(Inspection.anomaly_id == a.id).limit(1))
        ).scalar_one_or_none()
        if existing_insp is None:
            count = (await db.execute(select(func.count(Inspection.id)))).scalar_one()
            existing_insp = Inspection(
                case_code=f"INSP-{count + 101:04d}",
                consumer_id=a.consumer_id,
                meter_id=a.meter_id,
                anomaly_id=a.id,
                assigned_inspector_id=payload.assigned_inspector_id,
                assigned_inspector_name=sanitize_text(payload.assigned_inspector_name, 120) or "Assigned Field Team",
                inspection_status="Assigned",
                investigation_notes=notes or "Created from anomaly review workflow.",
                data_source=a.data_source,
            )
            db.add(existing_insp)
        else:
            existing_insp.assigned_inspector_id = payload.assigned_inspector_id
            existing_insp.assigned_inspector_name = sanitize_text(payload.assigned_inspector_name, 120)
            existing_insp.inspection_status = "Assigned"
        a.review_status = "Assigned"

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="ANOMALY_CASE_UPDATED",
        entity_type="anomaly_result",
        entity_id=str(a.id),
        details={"review_status": a.review_status},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(a)
    return await _serialize_anomaly(db, a)
