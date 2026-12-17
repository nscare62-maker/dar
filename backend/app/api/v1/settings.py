"""Settings, User Role Management (Admin), Audit Logs, and Global Search."""

import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, require_roles, sanitize_text
from app.db.database import get_db
from app.db.models import Alert, AnomalyResult, AuditLog, Consumer, Inspection, Meter, Profile
from app.services.audit import write_audit_log
from app.services.firebase_sync import set_firebase_custom_role, sync_document_to_firestore
from app.simulation.engine import get_or_create_sim_settings


router = APIRouter(tags=["Settings & Search"])


class UserRoleUpdate(BaseModel):
    role: Optional[Literal["Admin", "Operator", "Inspector", "Viewer"]] = None
    is_active: Optional[bool] = None
    department: Optional[str] = None


@router.get("/settings/users")
async def list_users(
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(Profile).order_by(Profile.role.asc(), Profile.full_name.asc()))).scalars().all()
    return {
        "items": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "department": u.department,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for u in rows
        ]
    }


@router.patch("/settings/users/{user_id}")
async def update_user_role(
    user_id: uuid.UUID,
    payload: UserRoleUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin")),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(Profile).where(Profile.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User profile not found.")

    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.department is not None:
        user.department = sanitize_text(payload.department, 100)

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="USER_PROFILE_ROLE_UPDATED",
        entity_type="profile",
        entity_id=str(user.id),
        details={"role": user.role, "is_active": user.is_active},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    if user.firebase_uid:
        await set_firebase_custom_role(user.firebase_uid, user.role)
        await sync_document_to_firestore(
            "profiles",
            user.firebase_uid,
            {
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role,
                "department": user.department,
                "is_active": user.is_active,
            },
        )
    return {"id": str(user.id), "email": user.email, "role": user.role, "is_active": user.is_active}


@router.get("/settings/audit-logs")
async def list_audit_logs(
    limit: int = Query(default=60, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(require_roles("Admin")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit))
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(l.id),
                "actor_email": l.actor_email,
                "actor_role": l.actor_role,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "details": l.details,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat(),
            }
            for l in rows
        ]
    }


@router.get("/search")
async def global_search(
    q: str = Query(..., min_length=1, max_length=100),
    mode: Optional[str] = Query(default=None, pattern="^(simulation|iot)$"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sim_settings = await get_or_create_sim_settings(db)
    active_mode = mode or sim_settings.operating_mode
    record_source = "simulation" if active_mode == "simulation" else "production"
    reading_source = "simulation" if active_mode == "simulation" else "iot"
    term = f"%{sanitize_text(q, 80)}%"

    consumers = (
        await db.execute(
            select(Consumer)
            .where(
                Consumer.record_source == record_source,
                or_(Consumer.full_name.ilike(term), Consumer.consumer_code.ilike(term), Consumer.email.ilike(term)),
            )
            .limit(5)
        )
    ).scalars().all()

    meters = (
        await db.execute(
            select(Meter)
            .where(
                Meter.record_source == record_source,
                or_(Meter.meter_code.ilike(term), Meter.location_label.ilike(term)),
            )
            .limit(5)
        )
    ).scalars().all()

    anomalies = (
        await db.execute(
            select(AnomalyResult)
            .where(
                AnomalyResult.data_source == reading_source,
                or_(AnomalyResult.anomaly_type.ilike(term), AnomalyResult.detection_reason.ilike(term)),
            )
            .limit(5)
        )
    ).scalars().all()

    inspections = (
        await db.execute(
            select(Inspection)
            .where(
                Inspection.data_source == reading_source,
                or_(Inspection.case_code.ilike(term), Inspection.assigned_inspector_name.ilike(term)),
            )
            .limit(5)
        )
    ).scalars().all()

    alerts = (
        await db.execute(
            select(Alert)
            .where(Alert.data_source == reading_source, Alert.title.ilike(term))
            .limit(5)
        )
    ).scalars().all()

    return {
        "consumers": [{"id": str(c.id), "label": f"{c.full_name} ({c.consumer_code})", "path": f"/consumers/{c.id}"} for c in consumers],
        "meters": [{"id": str(m.id), "label": f"{m.meter_code} ({m.status})", "path": f"/meters/{m.id}"} for m in meters],
        "anomalies": [{"id": str(a.id), "label": f"{a.anomaly_type} — {a.risk_category}", "path": f"/theft-detection/{a.id}"} for a in anomalies],
        "inspections": [{"id": str(i.id), "label": f"{i.case_code} — {i.inspection_status}", "path": "/inspections"} for i in inspections],
        "alerts": [{"id": str(al.id), "label": al.title, "path": "/alerts"} for al in alerts],
    }
