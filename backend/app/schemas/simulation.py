"""Pydantic schemas for Simulation Engine Controls & Mode Switching."""

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


OperatingMode = Literal["simulation", "iot"]


class SimulationSettingOut(BaseModel):
    operating_mode: OperatingMode
    auto_generate: bool
    interval_seconds: int
    anomaly_probability: float
    disconnect_probability: float
    feeder_loss_ratio: float
    active_scenario: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class SimulationSettingUpdate(BaseModel):
    operating_mode: Optional[OperatingMode] = None
    auto_generate: Optional[bool] = None
    interval_seconds: Optional[int] = Field(default=None, ge=2, le=300)
    anomaly_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    disconnect_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    feeder_loss_ratio: Optional[float] = Field(default=None, ge=0.0, le=0.5)
    active_scenario: Optional[
        Literal["normal_mixed", "night_spike", "bypass_drop", "feeder_mismatch", "comms_dropout"]
    ] = None


class SimulationInjectRequest(BaseModel):
    meter_id: Optional[str] = None
    anomaly_kind: Literal[
        "sudden_spike",
        "unexplained_drop",
        "night_anomaly",
        "feeder_mismatch",
        "comm_failure",
    ] = "sudden_spike"
