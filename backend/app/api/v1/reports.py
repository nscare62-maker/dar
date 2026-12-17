"""Reports preview and CSV/PDF export endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user
from app.db.database import get_db
from app.db.models import AnomalyResult, Consumer, EnergyReading, Inspection, Meter
from app.services.reporting import generate_csv_report, generate_pdf_report
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/reports", tags=["Reports"])


async def _build_report_dataset(
    db: AsyncSession,
    *,
    report_type: str,
    mode: str,
    date_from: Optional[datetime],
    date_to: Optional[datetime],
) -> Tuple[str, List[str], List[Dict[str, Any]], Dict[str, Any]]:
    reading_source = "simulation" if mode == "simulation" else "iot"
    record_source = "simulation" if mode == "simulation" else "production"

    consumers = {
        c.id: c
        for c in (await db.execute(select(Consumer).where(Consumer.record_source == record_source))).scalars().all()
    }
    meters = {
        m.id: m
        for m in (await db.execute(select(Meter).where(Meter.record_source == record_source))).scalars().all()
    }

    r_filters = [EnergyReading.data_source == reading_source]
    a_filters = [AnomalyResult.data_source == reading_source]
    i_filters = [Inspection.data_source == reading_source]
    if date_from:
        r_filters.append(EnergyReading.recorded_at >= date_from)
        a_filters.append(AnomalyResult.detected_at >= date_from)
    if date_to:
        r_filters.append(EnergyReading.recorded_at <= date_to)
        a_filters.append(AnomalyResult.detected_at <= date_to)

    readings = (
        await db.execute(select(EnergyReading).where(*r_filters).order_by(desc(EnergyReading.recorded_at)).limit(500))
    ).scalars().all()
    anomalies = (
        await db.execute(select(AnomalyResult).where(*a_filters).order_by(desc(AnomalyResult.detected_at)).limit(300))
    ).scalars().all()
    inspections = (
        await db.execute(select(Inspection).where(*i_filters).order_by(desc(Inspection.created_at)).limit(300))
    ).scalars().all()

    total_kwh = round(
        sum(
            (r.interval_kwh if r.interval_kwh is not None else max(0.0, r.power_w / 1000.0))
            for r in readings
            if r.meter_id in meters and meters[r.meter_id].meter_type != "feeder"
        ),
        2,
    )
    high_anom = sum(1 for a in anomalies if a.risk_category in ("High", "Critical"))
    open_insp = sum(1 for i in inspections if i.inspection_status in ("Pending", "Assigned", "Under Investigation"))
    resolved_insp = sum(1 for i in inspections if i.inspection_status == "Resolved")

    metadata = {
        "report_type": report_type,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "operating_mode": mode,
        "date_from": date_from.strftime("%Y-%m-%d") if date_from else "Beginning",
        "date_to": date_to.strftime("%Y-%m-%d") if date_to else "Present",
        "energy_summary": f"{total_kwh} kWh ({'Simulated' if mode == 'simulation' else 'Measured'}) across {len(readings)} readings",
        "anomaly_summary": f"{len(anomalies)} indicators ({high_anom} High/Critical)",
        "investigation_summary": f"{open_insp} active/pending, {resolved_insp} resolved ({len(inspections)} total)",
    }

    if report_type in ("daily", "weekly", "monthly"):
        title = f"{report_type.capitalize()} Energy Consumption Report"
        columns = ["Timestamp", "Meter", "Consumer", "Voltage(V)", "Current(A)", "Power(W)", "Energy(kWh)", "Source"]
        rows = [
            {
                "Timestamp": r.recorded_at.strftime("%Y-%m-%d %H:%M"),
                "Meter": meters[r.meter_id].meter_code if r.meter_id in meters else "N/A",
                "Consumer": consumers[r.consumer_id].full_name if r.consumer_id in consumers else "Feeder/Unassigned",
                "Voltage(V)": round(r.voltage, 1),
                "Current(A)": round(r.current_amp, 2),
                "Power(W)": round(r.power_w, 1),
                "Energy(kWh)": round(r.interval_kwh if r.interval_kwh is not None else r.energy_kwh, 3),
                "Source": r.measurement_type,
            }
            for r in readings[:150]
        ]
    elif report_type == "consumer":
        title = "Consumer Portfolio Energy Report"
        columns = ["Code", "Name", "Type", "Tariff", "Status", "Registered", "Source"]
        rows = [
            {
                "Code": c.consumer_code,
                "Name": c.full_name,
                "Type": c.connection_type,
                "Tariff": c.tariff_category,
                "Status": c.account_status,
                "Registered": c.registration_date.isoformat(),
                "Source": c.record_source,
            }
            for c in consumers.values()
        ]
    elif report_type == "meter":
        title = "Smart Meter Fleet Health Report"
        columns = ["MeterCode", "Type", "Status", "Firmware", "Failures", "Missing", "LastSeen"]
        rows = [
            {
                "MeterCode": m.meter_code,
                "Type": m.meter_type,
                "Status": m.status,
                "Firmware": m.firmware_version,
                "Failures": m.communication_failures,
                "Missing": m.missing_readings_count,
                "LastSeen": m.last_communication_at.strftime("%Y-%m-%d %H:%M") if m.last_communication_at else "Never",
            }
            for m in meters.values()
        ]
    elif report_type == "anomaly":
        title = "AI Anomaly Indicator Report"
        columns = ["DetectedAt", "Meter", "Consumer", "Risk", "Score", "AnomalyType", "Status"]
        rows = [
            {
                "DetectedAt": a.detected_at.strftime("%Y-%m-%d %H:%M"),
                "Meter": meters[a.meter_id].meter_code if a.meter_id in meters else "N/A",
                "Consumer": consumers[a.consumer_id].full_name if a.consumer_id in consumers else "Unassigned",
                "Risk": a.risk_category,
                "Score": round(a.anomaly_score, 3),
                "AnomalyType": a.anomaly_type,
                "Status": a.review_status,
            }
            for a in anomalies
        ]
    else:
        title = "Field Inspection & Investigation Report"
        columns = ["CaseCode", "Meter", "Consumer", "Inspector", "Date", "Status", "Findings"]
        rows = [
            {
                "CaseCode": i.case_code,
                "Meter": meters[i.meter_id].meter_code if i.meter_id in meters else "N/A",
                "Consumer": consumers[i.consumer_id].full_name if i.consumer_id in consumers else "Unassigned",
                "Inspector": i.assigned_inspector_name or "Unassigned",
                "Date": i.inspection_date.isoformat(),
                "Status": i.inspection_status,
                "Findings": (i.final_findings or i.investigation_notes or "Pending")[:60],
            }
            for i in inspections
        ]

    return title, columns, rows, metadata


@router.get("/preview")
async def preview_report(
    report_type: str = Query(default="daily", pattern="^(daily|weekly|monthly|consumer|meter|anomaly|inspection)$"),
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    title, columns, rows, metadata = await _build_report_dataset(
        db, report_type=report_type, mode=active_mode, date_from=date_from, date_to=date_to
    )
    return {"title": title, "metadata": metadata, "columns": columns, "rows": rows[:100], "total_rows": len(rows)}


@router.get("/export")
async def export_report(
    report_type: str = Query(default="daily", pattern="^(daily|weekly|monthly|consumer|meter|anomaly|inspection)$"),
    format: str = Query(default="csv", pattern="^(csv|pdf)$"),
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    title, columns, rows, metadata = await _build_report_dataset(
        db, report_type=report_type, mode=active_mode, date_from=date_from, date_to=date_to
    )

    filename = f"gridguard_{report_type}_{active_mode}_report.{format}"
    if format == "csv":
        content = generate_csv_report(columns, rows, metadata)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    pdf_bytes = generate_pdf_report(title=title, columns=columns, rows=rows, metadata=metadata)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
