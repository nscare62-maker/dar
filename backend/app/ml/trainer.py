"""Database-backed ML training pipeline for GRIDGUARD AI."""

from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AnomalyResult, EnergyReading, Inspection, Meter
from app.ml.detector import detector_singleton
from app.ml.features import extract_features_for_reading


async def train_detector_from_db(
    db: AsyncSession,
    *,
    mode: str = "simulation",
    contamination: float = 0.08,
    include_random_forest: bool = True,
) -> Dict[str, Any]:
    """Load historical readings from DB, extract rolling features, and train Isolation Forest."""
    stmt = select(EnergyReading).order_by(EnergyReading.recorded_at.asc())
    if mode in ("simulation", "iot"):
        stmt = stmt.where(EnergyReading.data_source == mode)

    readings = (await db.execute(stmt)).scalars().all()
    meters = {m.id: m for m in (await db.execute(select(Meter))).scalars().all()}

    # Optional supervision labels from resolved/dismissed inspections
    labeled_reading_ids: Dict[Any, int] = {}
    if include_random_forest:
        inspections = (await db.execute(select(Inspection))).scalars().all()
        anomalies = {a.id: a for a in (await db.execute(select(AnomalyResult))).scalars().all()}
        for insp in inspections:
            if insp.anomaly_id and insp.anomaly_id in anomalies and anomalies[insp.anomaly_id].reading_id:
                rid = anomalies[insp.anomaly_id].reading_id
                if insp.inspection_status == "Resolved":
                    labeled_reading_ids[rid] = 1
                elif insp.inspection_status == "Inconclusive":
                    labeled_reading_ids[rid] = 0

    history_by_meter: Dict[Any, List[float]] = defaultdict(list)
    feature_rows: List[Dict[str, Any]] = []
    labels: List[int] = []
    has_labels = len(labeled_reading_ids) >= 6

    for r in readings:
        meter = meters.get(r.meter_id)
        if meter and meter.meter_type == "feeder":
            continue
        hist = history_by_meter[r.meter_id]
        interval_val = r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0)
        feat = extract_features_for_reading(
            current_energy_kwh=interval_val,
            historical_kwh=hist,
            recorded_at=r.recorded_at,
            comm_status=meter.status if meter else "Online",
            feeder_energy_kwh=r.feeder_energy_kwh,
            voltage=r.voltage,
            current_amp=r.current_amp,
            power_w=r.power_w,
        )
        feature_rows.append(feat)
        if has_labels:
            labels.append(labeled_reading_ids.get(r.id, 0))
        hist.append(interval_val)

    meta = detector_singleton.fit(
        feature_rows,
        labels=labels if (has_labels and include_random_forest) else None,
        contamination=contamination,
    )
    return meta
