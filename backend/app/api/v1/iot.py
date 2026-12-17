"""ESP32 + PZEM-004T IoT Device Management & Authenticated Telemetry Ingestion."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    AuthenticatedUser,
    generate_device_api_key,
    get_current_user,
    require_roles,
    sanitize_text,
    verify_device_api_key,
)
from app.db.database import get_db
from app.db.models import IoTDevice, Meter
from app.schemas.iot import (
    IoTDeviceCreate,
    IoTDeviceOut,
    IoTDeviceRegistrationResponse,
    IoTDeviceUpdate,
    IoTReadingPayload,
)
from app.services.audit import write_audit_log
from app.services.pipeline import process_and_store_reading


router = APIRouter(prefix="/iot", tags=["IoT Devices & Ingestion"])


async def _serialize_device(db: AsyncSession, d: IoTDevice) -> IoTDeviceOut:
    m = (await db.execute(select(Meter).where(Meter.id == d.meter_id))).scalar_one_or_none() if d.meter_id else None
    return IoTDeviceOut(
        id=d.id,
        device_id=d.device_id,
        meter_id=d.meter_id,
        meter_code=m.meter_code if m else None,
        device_name=d.device_name,
        hardware_model=d.hardware_model,
        firmware_version=d.firmware_version,
        api_key_prefix=d.api_key_prefix,
        status=d.status,
        last_communication_at=d.last_communication_at,
        last_ip=d.last_ip,
        record_source=d.record_source,
        created_at=d.created_at,
    )


@router.get("/devices")
async def list_iot_devices(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(select(IoTDevice).order_by(desc(IoTDevice.created_at)))
    ).scalars().all()
    items = [await _serialize_device(db, r) for r in rows]
    return {"items": items, "total": len(items)}


@router.post("/devices", response_model=IoTDeviceRegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register_iot_device(
    payload: IoTDeviceCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    dup = (await db.execute(select(IoTDevice).where(IoTDevice.device_id == payload.device_id))).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=409, detail=f"Device ID '{payload.device_id}' is already registered.")

    meter = (await db.execute(select(Meter).where(Meter.id == payload.meter_id))).scalar_one_or_none()
    if not meter:
        raise HTTPException(status_code=404, detail="Target meter not found.")
    if meter.record_source != "production":
        raise HTTPException(
            status_code=400,
            detail="Hardware ESP32 devices can only be bound to production Live IoT meters, not simulation meters.",
        )

    raw_key, prefix, key_hash = generate_device_api_key()
    device = IoTDevice(
        device_id=payload.device_id,
        meter_id=meter.id,
        device_name=payload.device_name,
        hardware_model=payload.hardware_model,
        firmware_version=payload.firmware_version,
        api_key_hash=key_hash,
        api_key_prefix=prefix,
        status="offline",
        record_source="production",
    )
    db.add(device)
    await db.flush()

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="IOT_DEVICE_REGISTERED",
        entity_type="iot_device",
        entity_id=device.device_id,
        details={"meter_code": meter.meter_code},
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(device)

    return IoTDeviceRegistrationResponse(device=await _serialize_device(db, device), api_key=raw_key)


@router.patch("/devices/{device_uuid}", response_model=IoTDeviceOut)
async def update_iot_device(
    device_uuid: uuid.UUID,
    payload: IoTDeviceUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    device = (await db.execute(select(IoTDevice).where(IoTDevice.id == device_uuid))).scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="IoT device not found.")

    if payload.meter_id is not None:
        meter = (await db.execute(select(Meter).where(Meter.id == payload.meter_id))).scalar_one_or_none()
        if not meter or meter.record_source != "production":
            raise HTTPException(status_code=400, detail="Device must bind to a valid production meter.")
        device.meter_id = meter.id
    if payload.device_name is not None:
        device.device_name = sanitize_text(payload.device_name, 120)
    if payload.firmware_version is not None:
        device.firmware_version = sanitize_text(payload.firmware_version, 40)
    if payload.status is not None:
        device.status = payload.status

    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="IOT_DEVICE_UPDATED",
        entity_type="iot_device",
        entity_id=device.device_id,
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(device)
    return await _serialize_device(db, device)


@router.post("/devices/{device_uuid}/revoke", response_model=IoTDeviceOut)
async def revoke_iot_device(
    device_uuid: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_roles("Admin", "Operator")),
    db: AsyncSession = Depends(get_db),
):
    device = (await db.execute(select(IoTDevice).where(IoTDevice.id == device_uuid))).scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="IoT device not found.")

    device.status = "revoked"
    await write_audit_log(
        db,
        actor_id=current_user.id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        action="IOT_DEVICE_REVOKED",
        entity_type="iot_device",
        entity_id=device.device_id,
        ip_address=request.client.host if request.client else "",
    )
    await db.commit()
    await db.refresh(device)
    return await _serialize_device(db, device)


@router.post("/readings", status_code=status.HTTP_201_CREATED)
async def ingest_esp32_reading(
    payload: IoTReadingPayload,
    request: Request,
    x_device_id: Optional[str] = Header(default=None, alias="X-Device-ID"),
    x_device_key: Optional[str] = Header(default=None, alias="X-Device-Key"),
    authorization: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticated hardware telemetry ingestion endpoint for ESP32 + PZEM-004T.
    Validates device registration, HMAC API key, revocation status, and authorized meter binding.
    """
    provided_key = x_device_key
    if not provided_key and authorization and authorization.lower().startswith("bearer "):
        provided_key = authorization.split(" ", 1)[1].strip()

    if not provided_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing device authentication key (X-Device-Key or Bearer token).",
        )

    if x_device_id and x_device_id != payload.device_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Header X-Device-ID does not match payload device_id.",
        )

    device = (await db.execute(select(IoTDevice).where(IoTDevice.device_id == payload.device_id))).scalar_one_or_none()
    if device is None:
        await write_audit_log(
            db,
            actor_id=None,
            actor_email=payload.device_id,
            actor_role="iot_device",
            action="IOT_AUTH_REJECTED_UNREGISTERED",
            entity_type="iot_device",
            entity_id=payload.device_id,
            ip_address=request.client.host if request.client else "",
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Unregistered IoT device.")

    if device.status == "revoked":
        raise HTTPException(status_code=403, detail="IoT device credentials have been revoked.")

    if not verify_device_api_key(provided_key, device.api_key_hash):
        await write_audit_log(
            db,
            actor_id=None,
            actor_email=device.device_id,
            actor_role="iot_device",
            action="IOT_AUTH_REJECTED_BAD_KEY",
            entity_type="iot_device",
            entity_id=device.device_id,
            ip_address=request.client.host if request.client else "",
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Invalid IoT device key.")

    if not device.meter_id:
        raise HTTPException(status_code=403, detail="Device is not assigned to any authorized meter.")

    meter = (await db.execute(select(Meter).where(Meter.id == device.meter_id))).scalar_one_or_none()
    if meter is None or meter.meter_code != payload.meter_id:
        await write_audit_log(
            db,
            actor_id=None,
            actor_email=device.device_id,
            actor_role="iot_device",
            action="IOT_METER_BINDING_MISMATCH",
            entity_type="iot_device",
            entity_id=device.device_id,
            details={"supplied_meter_id": payload.meter_id, "authorized_meter": meter.meter_code if meter else None},
            ip_address=request.client.host if request.client else "",
        )
        await db.commit()
        raise HTTPException(
            status_code=403,
            detail="Device is not authorized to report telemetry for the supplied meter_id.",
        )

    now = payload.timestamp or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    device.status = "active"
    device.last_communication_at = now
    device.last_ip = request.client.host if request.client else ""

    reading, anomaly, alert, outcome = await process_and_store_reading(
        db,
        meter=meter,
        voltage=payload.voltage,
        current_amp=payload.current,
        power_w=payload.power,
        energy_kwh=payload.energy_kwh,
        power_factor=payload.power_factor,
        frequency_hz=payload.frequency_hz,
        data_source="iot",
        measurement_type="measured",
        iot_device_id=device.id,
        recorded_at=now,
        create_alerts=True,
    )
    await db.commit()

    return {
        "status": "accepted",
        "reading_id": str(reading.id),
        "device_id": device.device_id,
        "meter_code": meter.meter_code,
        "data_source": "iot",
        "measurement_type": "measured",
        "anomaly_evaluation": {
            "anomaly_id": str(anomaly.id) if anomaly else None,
            "anomaly_score": outcome.anomaly_score,
            "risk_category": outcome.risk_category,
            "inference_mode": outcome.inference_mode,
        },
        "alert_created": alert is not None,
    }
