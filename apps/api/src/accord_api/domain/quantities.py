from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Unit(StrEnum):
    UNIT = "unit"
    KG = "kg"
    HOUR = "hour"
    VISIT = "visit"
    PIECE = "piece"


class Quantity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: Annotated[int, Field(strict=True, ge=0)]
    unit: Unit
