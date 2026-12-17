"""Pydantic schemas for Consumers."""

import uuid
from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import sanitize_text


ConnectionType = Literal["Residential", "Commercial", "Industrial", "Agricultural", "Municipal"]
TariffCategory = Literal["LT-1 Domestic", "LT-2 Commercial", "HT-1 Industrial", "LT-3 Agriculture", "Public Utility"]
AccountStatus = Literal["Active", "Suspended", "Deactivated", "Pending"]


class ConsumerBase(BaseModel):
    consumer_code: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=160)
    email: EmailStr
    address: str = Field(..., min_length=4, max_length=400)
    contact_number: str = Field(..., min_length=6, max_length=40)
    connection_type: ConnectionType
    tariff_category: TariffCategory
    registration_date: Optional[date] = None
    account_status: AccountStatus = "Active"

    @field_validator("consumer_code", "full_name", "address", "contact_number")
    @classmethod
    def clean_strings(cls, v: str) -> str:
        return sanitize_text(v, max_len=400)


class ConsumerCreate(ConsumerBase):
    meter_id: Optional[uuid.UUID] = None
    record_source: Literal["simulation", "production"] = "production"


class ConsumerUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=160)
    email: Optional[EmailStr] = None
    address: Optional[str] = Field(None, min_length=4, max_length=400)
    contact_number: Optional[str] = Field(None, min_length=6, max_length=40)
    connection_type: Optional[ConnectionType] = None
    tariff_category: Optional[TariffCategory] = None
    account_status: Optional[AccountStatus] = None
    meter_id: Optional[uuid.UUID] = None


class ConsumerOut(BaseModel):
    id: uuid.UUID
    consumer_code: str
    full_name: str
    email: str
    address: str
    contact_number: str
    connection_type: str
    tariff_category: str
    registration_date: date
    account_status: str
    record_source: str
    meter_id: Optional[uuid.UUID] = None
    meter_code: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
