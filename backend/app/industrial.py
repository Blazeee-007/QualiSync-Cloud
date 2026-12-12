from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

FACTORIES = ("Alpha", "Beta", "Gamma")
EQUIPMENT = ("CMM", "Optical", "Sensor", "Quality", "Production")


class Inspection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    correlation_id: UUID
    inspection_id: UUID
    factory: Literal["Alpha", "Beta", "Gamma"]
    machine: str = Field(min_length=1, max_length=48)
    batch_id: str = Field(min_length=1, max_length=48)
    product_id: str = Field(min_length=1, max_length=48)
    measured_at: datetime
    nominal: float
    actual: float
    lower: float
    upper: float
    unit: Literal["mm", "µm"]
    temperature: float
    equipment_status: Literal["online"]
    operator_reference: str = Field(min_length=1, max_length=48)

    @model_validator(mode="after")
    def check_equipment(self):
        if self.machine not in {f"{self.factory}-{kind}" for kind in EQUIPMENT}:
            raise ValueError("Machine does not belong to this factory")
        if not self.lower <= self.nominal <= self.upper:
            raise ValueError("Nominal measurement is outside the tolerance interval")
        if self.measured_at.utcoffset() is None:
            raise ValueError("Measurement timestamp must include a timezone")
        return self

    def record(self):
        return {**self.model_dump(mode="json"), "schema_version": 1,
                "quality_result": "PASS" if self.lower <= self.actual <= self.upper else "FAIL"}
