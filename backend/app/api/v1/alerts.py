"""Alert Center endpoints: filtering, mark read, resolve, and inspection linking."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles, sanitize_text
from app.db.database import get_db
from app.db.models import Alert, Consumer, Inspection, Meter
from app.schemas.alert import AlertOut, AlertUpdate
from app.services.audit import write_audit_log
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(prefix="/alerts", tags=["Alerts"])


async def _serialize_alert(db: AsyncSession, a: Alert) -> AlertOut:
    m = (await db.execute(select(Meter).where(Meter.id == a.meter_id))).scalar_one_or_none()
    c = (
        (await db.execute(select(Consumer).where(Consumer.id == a.consumer_id))).scalar_one_or_none()
        if a.consumer_id
        else None
    )
    return AlertOut(
        id=a.id,
        meter_id=a.meter_id,
        meter_code=m.meter_code if m else None,
        consumer_id=a.consumer_id,
        consumer_name=c.full_name if c else None,
        anomaly_id=a.anomaly_id,
        category=a.category,
        priority=a.priority,
        title=a.title,
        message=a.message,
        is_read=a.is_read,
        is_resolved=a.is_resolved,
        resolved_at=a.resolved_at,
        data_source=a.data_source,
        created_at=a.created_at,
    )


@router.get("")
async def list_alerts(
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    priority: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    is_resolved: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    reading_source = "simulation" if active_mode == "simulation" else "iot"

    filters = [Alert.data_source == reading_source]
    if priority:
        filters.append(Alert.priority == priority)
    if category:
        filters.append(Alert.category == category)
    if is_resolved is not None:
        filters.append(Alert.is_resolved == is_resolved)

    rows = (await db.execute(select(Alert).where(*filters).order_by(desc(Alert.created_at)))).scalars().all()
    items = [await _serialize_alert(db, r) for r in rows]

    if search:
        s = sanitize_text(search, 80).lower()
        items = [
            it
            for it in items
            if s in (it.meter_code or "").lower()
            or s in it.title.lower()
            or s in (it.consumer_name or "").lower()
        ]

    unread_count = sum(1 for it in items if not it.is_read)
    total = len(items)
    return {
        "operating_mode": active_mode,
        "unread_count": unread_count,
        "items": items[offset : offset + limit],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.patch("/{alert_id}", response_model=AlertOut)
async def update_alert(
    alert_id: uuid.UUID,
    payload: AlertUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator", "Inspector")),
    db: AsyncSession = Depends(get_db),
):
    a = (await db.execute(select(Alert).where(Alert.id == alert_id))).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found.")

    if payload.is_read is not None:
        a.is_read = payload.is_read
    if payload.is_resolved is not None:
        a.is_resolved = payload.is_resolved
        if payload.is_resolved:
            a.resolved_at = datetime.now(timezone.utc)
            a.resolved_by = current_user.id
            a.is_read = True
        else:
            a.resolved_at = None
            a.resolved_by = None

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="ALERT_UPDATED",
        entity_type="alert",
        entity_id=str(a.id),
        details={"is_read": a.is_read, "is_resolved": a.is_resolved},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(a)
    return await _serialize_alert(db, a)


@router.post("/{alert_id}/link-inspection")
async def link_alert_to_inspection(
    alert_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    a = (await db.execute(select(Alert).where(Alert.id == alert_id))).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found.")

    existing = (await db.execute(select(Inspection).where(Inspection.alert_id == a.id).limit(1))).scalar_one_or_none()
    if existing:
        return {"message": "Alert already linked to inspection case.", "inspection_id": str(existing.id), "case_code": existing.case_code}

    count = (await db.execute(select(func.count(Inspection.id)))).scalar_one()
    insp = Inspection(
        case_code=f"INSP-{count + 101:04d}",
        consumer_id=a.consumer_id,
        meter_id=a.meter_id,
        anomaly_id=a.anomaly_id,
        alert_id=a.id,
        assigned_inspector_name="Pending Assignment",
        investigation_notes=f"Escalated from alert: {a.title}",
        inspection_status="Pending",
        data_source=a.data_source,
    )
    db.add(insp)
    a.is_read = True

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="ALERT_ESCALATED_TO_INSPECTION",
        entity_type="inspection",
        entity_id=insp.case_code,
        details={"alert_id": str(a.id)},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(insp)
    return {"message": "Inspection case created from alert.", "inspection_id": str(insp.id), "case_code": insp.case_code}
