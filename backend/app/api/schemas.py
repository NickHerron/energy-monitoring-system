from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class TimeRange(BaseModel):
    start: datetime | None = None
    end: datetime | None = None
    meter_id: str = "MTR-MAIN"

    @field_validator("meter_id")
    @classmethod
    def meter_id_shape(cls, value: str) -> str:
        if not value or len(value) > 32:
            raise ValueError("meter_id is invalid")
        return value


class ReadingOut(BaseModel):
    meter_id: str
    ts_utc: str
    demand_kw: float
    energy_kwh: float = Field(description="Interval energy derived as demand_kw × 0.25 h")
