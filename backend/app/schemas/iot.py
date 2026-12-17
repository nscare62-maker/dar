"""Pydantic schemas for IoT Device Registration & ESP32 Telemetry Ingestion."""

import uuid
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

from app.core.security import sanitize_text


class IoTDeviceCreate(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    meter_id: uuid.UUID
    device_name: str = Field(..., min_length=2, max_length=120)
    hardware_model: str = Field(default="ESP32-WROOM + PZEM-004T", max_length=100)
    firmware_version: str = Field(default="1.0.0", max_length=40)

    @field_validator("device_name", "hardware_model", "firmware_version")
    @classmethod
    def clean_fields(cls, v: str) -> str:
        return sanitize_text(v, max_len=120)


class IoTDeviceUpdate(BaseModel):
    meter_id: Optional[uuid.UUID] = None
    device_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    firmware_version: Optional[str] = Field(default=None, max_length=40)
    status: Optional[Literal["active", "offline", "revoked", "maintenance"]] = None


class IoTDeviceOut(BaseModel):
    id: uuid.UUID
    device_id: str
    meter_id: Optional[uuid.UUID] = None
    meter_code: Optional[str] = None
    device_name: str
    hardware_model: str
    firmware_version: str
    api_key_prefix: str
    status: str
    last_communication_at: Optional[datetime] = None
    last_ip: Optional[str] = None
    record_source: str
    created_at: datetime

    model_config = {"from_attributes": True}


class IoTDeviceRegistrationResponse(BaseModel):
    device: IoTDeviceOut
    api_key: str
    warning: str = "Store this device API key securely on your ESP32. It will not be shown again."


class IoTReadingPayload(BaseModel):
    """Strict validation schema for ESP32 + PZEM-004T POST /api/v1/iot/readings."""
    device_id: str = Field(..., min_length=3, max_length=64)
    meter_id: str = Field(..., min_length=2, max_length=64)
    voltage: float = Field(..., ge=0.0, le=500.0)
    current: float = Field(..., ge=0.0, le=500.0)
    power: float = Field(..., ge=0.0, le=250000.0)
    energy_kwh: float = Field(..., ge=0.0, le=10000000.0)
    power_factor: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    frequency_hz: Optional[float] = Field(default=None, ge=40.0, le=70.0)
    timestamp: Optional[datetime] = None
