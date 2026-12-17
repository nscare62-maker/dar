"""Inspection & Investigation Workflow routes with strict Inspector/Admin RBAC."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles, sanitize_text
from app.db.database import get_db
from app.db.models import AnomalyResult, Consumer, Inspection, Meter
from app.schemas.alert import InspectionCreate, InspectionOut, InspectionUpdate
from app.services.audit import write_audit_log
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/inspections", tags=["Inspections"])


async def _serialize_inspection(db: AsyncSession, i: Inspection) -> InspectionOut:
    m = (await db.execute(select(Meter).where(Meter.id == i.meter_id))).scalar_one_or_none()
    c = (
        (await db.execute(select(Consumer).where(Consumer.id == i.consumer_id))).scalar_one_or_none()
        if i.consumer_id
        else None
    )
    return InspectionOut(
        id=i.id,
        case_code=i.case_code,
        consumer_id=i.consumer_id,
        consumer_code=c.consumer_code if c else None,
        consumer_name=c.full_name if c else None,
        meter_id=i.meter_id,
        meter_code=m.meter_code if m else None,
        anomaly_id=i.anomaly_id,
        alert_id=i.alert_id,
        assigned_inspector_id=i.assigned_inspector_id,
        assigned_inspector_name=i.assigned_inspector_name,
        inspection_date=i.inspection_date,
        investigation_notes=i.investigation_notes,
        inspection_status=i.inspection_status,
        final_findings=i.final_findings,
        evidence_references=i.evidence_references or [],
        reviewed_by=i.reviewed_by,
        reviewed_at=i.reviewed_at,
        data_source=i.data_source,
        created_at=i.created_at,
        updated_at=i.updated_at,
    )


@router.get("")
async def list_inspections(
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    inspection_status: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    reading_source = "simulation" if active_mode == "simulation" else "iot"

    filters = [Inspection.data_source == reading_source]
    if inspection_status:
        filters.append(Inspection.inspection_status == inspection_status)
    if current_user.role == "Inspector":
        filters.append(
            (Inspection.assigned_inspector_id == current_user.id)
            | (Inspection.assigned_inspector_id.is_(None))
        )

    total = (await db.execute(select(func.count(Inspection.id)).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(Inspection).where(*filters).order_by(desc(Inspection.created_at)).limit(limit).offset(offset)
        )
    ).scalars().all()
    items = [await _serialize_inspection(db, r) for r in rows]
    return {"operating_mode": active_mode, "items": items, "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=InspectionOut, status_code=status.HTTP_201_CREATED)
async def create_inspection(
    payload: InspectionCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    meter = (await db.execute(select(Meter).where(Meter.id == payload.meter_id))).scalar_one_or_none()
    if not meter:
        raise HTTPException(status_code=404, detail="Meter not found.")

    count = (await db.execute(select(func.count(Inspection.id)))).scalar_one()
    sim_settings = await get_or_create_sim_settings(db)
    source = payload.data_source or sim_settings.operating_mode

    insp = Inspection(
        case_code=f"INSP-{count + 101:04d}",
        consumer_id=payload.consumer_id or meter.consumer_id,
        meter_id=meter.id,
        anomaly_id=payload.anomaly_id,
        alert_id=payload.alert_id,
        assigned_inspector_id=payload.assigned_inspector_id,
        assigned_inspector_name=sanitize_text(payload.assigned_inspector_name, 120) or "Unassigned",
        investigation_notes=sanitize_text(payload.investigation_notes, 3000),
        inspection_status="Assigned" if (payload.assigned_inspector_id or payload.assigned_inspector_name) else "Pending",
        data_source=source,
    )
    if payload.inspection_date:
        insp.inspection_date = payload.inspection_date
    db.add(insp)
    await db.flush()

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="INSPECTION_CREATED",
        entity_type="inspection",
        entity_id=insp.case_code,
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(insp)
    return await _serialize_inspection(db, insp)


@router.patch("/{inspection_id}", response_model=InspectionOut)
async def update_inspection(
    inspection_id: uuid.UUID,
    payload: InspectionUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator", "Inspector")),
    db: AsyncSession = Depends(get_db),
):
    insp = (await db.execute(select(Inspection).where(Inspection.id == inspection_id))).scalar_one_or_none()
    if not insp:
        raise HTTPException(status_code=404, detail="Inspection case not found.")

    if current_user.role == "Inspector" and insp.assigned_inspector_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="Inspectors can only update cases assigned to them.")

    if payload.assigned_inspector_id is not None or payload.assigned_inspector_name is not None:
        if current_user.role not in ("Admin", "Operator"):
            raise HTTPException(status_code=403, detail="Only Admin or Operator can assign inspectors.")
        insp.assigned_inspector_id = payload.assigned_inspector_id
        if payload.assigned_inspector_name is not None:
            insp.assigned_inspector_name = sanitize_text(payload.assigned_inspector_name, 120)

    if payload.inspection_date is not None:
        insp.inspection_date = payload.inspection_date
    if payload.investigation_notes is not None:
        insp.investigation_notes = sanitize_text(payload.investigation_notes, 3000)
    if payload.inspection_status is not None:
        insp.inspection_status = payload.inspection_status
    if payload.final_findings is not None:
        insp.final_findings = sanitize_text(payload.final_findings, 4000)
    if payload.evidence_references is not None:
        insp.evidence_references = payload.evidence_references

    if payload.approve_review:
        if current_user.role != "Admin":
            raise HTTPException(status_code=403, detail="Only Admin can perform final review sign-off.")
        insp.reviewed_by = current_user.id
        insp.reviewed_at = datetime.now(timezone.utc)

    # Sync linked anomaly review status on resolution
    if insp.anomaly_id and insp.inspection_status in ("Resolved", "Inconclusive"):
        anom = (await db.execute(select(AnomalyResult).where(AnomalyResult.id == insp.anomaly_id))).scalar_one_or_none()
        if anom:
            anom.review_status = "Resolved" if insp.inspection_status == "Resolved" else "Dismissed"

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="INSPECTION_UPDATED",
        entity_type="inspection",
        entity_id=insp.case_code,
        details={"status": insp.inspection_status},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(insp)
    return await _serialize_inspection(db, insp)
