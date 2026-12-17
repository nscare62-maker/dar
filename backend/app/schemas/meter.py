"""Pydantic schemas for Smart Meters."""

import uuid
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

from app.core.security import sanitize_text


MeterStatus = Literal["Online", "Offline", "Warning", "Maintenance"]
MeterType = Literal["consumer", "feeder"]


class MeterCreate(BaseModel):
    meter_code: str = Field(..., min_length=3, max_length=64)
    consumer_id: Optional[uuid.UUID] = None
    feeder_id: Optional[uuid.UUID] = None
    meter_type: MeterType = "consumer"
    status: MeterStatus = "Offline"
    firmware_version: str = Field(default="PZEM-v2.1", max_length=50)
    location_label: str = Field(default="", max_length=200)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    record_source: Literal["simulation", "production"] = "production"

    @field_validator("meter_code", "firmware_version", "location_label")
    @classmethod
    def clean_text(cls, v: str) -> str:
        return sanitize_text(v, max_len=200)


class MeterUpdate(BaseModel):
    consumer_id: Optional[uuid.UUID] = None
    feeder_id: Optional[uuid.UUID] = None
    meter_type: Optional[MeterType] = None
    status: Optional[MeterStatus] = None
    firmware_version: Optional[str] = Field(default=None, max_length=50)
    location_label: Optional[str] = Field(default=None, max_length=200)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


class MeterCoordinatesUpdate(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    location_label: Optional[str] = Field(default=None, max_length=200)


class MeterOut(BaseModel):
    id: uuid.UUID
    meter_code: str
    consumer_id: Optional[uuid.UUID] = None
    consumer_name: Optional[str] = None
    consumer_code: Optional[str] = None
    feeder_id: Optional[uuid.UUID] = None
    meter_type: str
    status: str
    firmware_version: str
    location_label: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    last_communication_at: Optional[datetime] = None
    communication_failures: int
    missing_readings_count: int
    record_source: str
    latest_risk_category: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
