"""Pydantic schemas for AI Anomaly Results and ML Pipeline."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.core.security import sanitize_text


RiskCategory = Literal["Normal", "Low", "Medium", "High", "Critical"]
ReviewStatus = Literal["Pending", "Under Review", "Assigned", "Resolved", "Dismissed"]


class AnomalyOut(BaseModel):
    id: uuid.UUID
    meter_id: uuid.UUID
    meter_code: Optional[str] = None
    consumer_id: Optional[uuid.UUID] = None
    consumer_code: Optional[str] = None
    consumer_name: Optional[str] = None
    reading_id: Optional[uuid.UUID] = None
    anomaly_score: float
    risk_category: RiskCategory
    anomaly_type: str
    detection_reason: str
    recommended_action: str
    review_status: ReviewStatus
    investigation_notes: str
    inference_mode: str
    model_version: str
    feature_snapshot: Dict[str, Any]
    data_source: str
    detected_at: datetime
    disclaimer: str = (
        "AI/statistical anomaly indicator only. Requires field inspection; does not prove electricity theft."
    )

    model_config = {"from_attributes": True}


class AnomalyUpdate(BaseModel):
    review_status: Optional[ReviewStatus] = None
    investigation_notes: Optional[str] = Field(default=None, max_length=2000)
    assigned_inspector_id: Optional[uuid.UUID] = None
    assigned_inspector_name: Optional[str] = Field(default=None, max_length=120)

    def clean_notes(self) -> Optional[str]:
        return sanitize_text(self.investigation_notes, max_len=2000) if self.investigation_notes is not None else None


class MLPredictRequest(BaseModel):
    meter_id: uuid.UUID
    current_energy_kwh: float = Field(..., ge=0)
    previous_energy_kwh: Optional[float] = Field(default=None, ge=0)
    voltage: float = Field(default=230.0, ge=0, le=600)
    current_amp: float = Field(default=4.0, ge=0, le=1000)
    power_w: float = Field(default=920.0, ge=0, le=500000)
    feeder_energy_kwh: Optional[float] = Field(default=None, ge=0)
    communication_status: Literal["Online", "Offline", "Warning", "Maintenance"] = "Online"
    recorded_at: Optional[datetime] = None


class MLTrainRequest(BaseModel):
    mode: Literal["simulation", "iot", "all"] = "simulation"
    contamination: float = Field(default=0.08, ge=0.01, le=0.4)
    include_random_forest: bool = True


class MLModelStatus(BaseModel):
    model_version: str
    is_ml_trained: bool
    active_inference_mode: str
    training_samples: int
    min_required_samples: int
    has_random_forest: bool
    trained_at: Optional[str] = None
    feature_names: List[str]
    disclaimer: str
