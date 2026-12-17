"""Pydantic schemas for Alerts and Inspections."""

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


AlertPriority = Literal["Low", "Medium", "High", "Critical"]
AlertCategory = Literal[
    "Abnormal consumption",
    "Possible meter tampering indicator",
    "Unexpected meter disconnection",
    "Communication failure",
    "High energy usage",
    "Feeder and consumer energy mismatch",
]
InspectionStatus = Literal["Pending", "Assigned", "Under Investigation", "Resolved", "Inconclusive"]


class AlertOut(BaseModel):
    id: uuid.UUID
    meter_id: uuid.UUID
    meter_code: Optional[str] = None
    consumer_id: Optional[uuid.UUID] = None
    consumer_name: Optional[str] = None
    anomaly_id: Optional[uuid.UUID] = None
    category: str
    priority: AlertPriority
    title: str
    message: str
    is_read: bool
    is_resolved: bool
    resolved_at: Optional[datetime] = None
    data_source: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AlertUpdate(BaseModel):
    is_read: Optional[bool] = None
    is_resolved: Optional[bool] = None


class InspectionCreate(BaseModel):
    consumer_id: Optional[uuid.UUID] = None
    meter_id: uuid.UUID
    anomaly_id: Optional[uuid.UUID] = None
    alert_id: Optional[uuid.UUID] = None
    assigned_inspector_id: Optional[uuid.UUID] = None
    assigned_inspector_name: str = Field(default="", max_length=120)
    inspection_date: Optional[date] = None
    investigation_notes: str = Field(default="", max_length=3000)
    data_source: Literal["simulation", "iot"] = "simulation"


class InspectionUpdate(BaseModel):
    assigned_inspector_id: Optional[uuid.UUID] = None
    assigned_inspector_name: Optional[str] = Field(default=None, max_length=120)
    inspection_date: Optional[date] = None
    investigation_notes: Optional[str] = Field(default=None, max_length=3000)
    inspection_status: Optional[InspectionStatus] = None
    final_findings: Optional[str] = Field(default=None, max_length=4000)
    evidence_references: Optional[List[Dict[str, Any]]] = None
    approve_review: Optional[bool] = None


class InspectionOut(BaseModel):
    id: uuid.UUID
    case_code: str
    consumer_id: Optional[uuid.UUID] = None
    consumer_code: Optional[str] = None
    consumer_name: Optional[str] = None
    meter_id: uuid.UUID
    meter_code: Optional[str] = None
    anomaly_id: Optional[uuid.UUID] = None
    alert_id: Optional[uuid.UUID] = None
    assigned_inspector_id: Optional[uuid.UUID] = None
    assigned_inspector_name: str
    inspection_date: date
    investigation_notes: str
    inspection_status: InspectionStatus
    final_findings: str
    evidence_references: List[Dict[str, Any]]
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    data_source: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
