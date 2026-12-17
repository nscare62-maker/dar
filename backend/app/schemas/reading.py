"""Pydantic schemas for Energy Readings."""

import uuid
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


class EnergyReadingCreate(BaseModel):
    meter_id: uuid.UUID
    voltage: float = Field(..., ge=0, le=600)
    current_amp: float = Field(..., ge=0, le=1000)
    power_w: float = Field(..., ge=0, le=500000)
    energy_kwh: float = Field(..., ge=0)
    interval_kwh: Optional[float] = Field(default=None, ge=0)
    power_factor: Optional[float] = Field(default=None, ge=0, le=1)
    frequency_hz: Optional[float] = Field(default=None, ge=40, le=70)
    feeder_energy_kwh: Optional[float] = Field(default=None, ge=0)
    recorded_at: Optional[datetime] = None


class EnergyReadingOut(BaseModel):
    id: uuid.UUID
    meter_id: uuid.UUID
    meter_code: Optional[str] = None
    consumer_id: Optional[uuid.UUID] = None
    consumer_code: Optional[str] = None
    consumer_name: Optional[str] = None
    iot_device_id: Optional[uuid.UUID] = None
    voltage: float
    current_amp: float
    power_w: float
    energy_kwh: float
    interval_kwh: Optional[float] = None
    power_factor: Optional[float] = None
    frequency_hz: Optional[float] = None
    feeder_energy_kwh: Optional[float] = None
    connection_status: Optional[str] = None
    data_source: Literal["simulation", "iot"]
    measurement_type: Literal["measured", "simulated", "estimated"]
    recorded_at: datetime

    model_config = {"from_attributes": True}
