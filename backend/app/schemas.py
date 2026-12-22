from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .safety import ALL_SIGNS, RED_FLAGS

Exudate = Literal["none", "light", "moderate", "heavy"]


class PatientIn(BaseModel):
    code: str = Field(pattern=r"^WL-\d{4}$")
    name: str = Field(min_length=2, max_length=80)
    birth_year: int = Field(ge=1900, le=2026)


class EpisodeIn(BaseModel):
    site: str = Field(min_length=2, max_length=80)
    started_on: date


class BoundaryIn(BaseModel):
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=400)
    source: Literal["manual", "model", "model_edited"] = "manual"


class TapIn(BaseModel):
    x: float = Field(ge=0, le=20000)
    y: float = Field(ge=0, le=20000)


class ObservationsIn(BaseModel):
    signs: list[str] = Field(default=[], max_length=30)
    red_flags: list[str] = Field(default=[], max_length=20)
    resp_rate: int | None = Field(default=None, ge=4, le=60)
    spo2: int | None = Field(default=None, ge=50, le=100)
    on_oxygen: bool = False
    spo2_scale2: bool = False
    systolic: int | None = Field(default=None, ge=50, le=260)
    usual_systolic: int | None = Field(default=None, ge=50, le=260)
    pulse: int | None = Field(default=None, ge=20, le=220)
    temp: float | None = Field(default=None, ge=30, le=43)
    acvpu: Literal["A", "C", "V", "P", "U"] | None = None
    ruler_length: float | None = Field(default=None, gt=0, le=60)
    ruler_width: float | None = Field(default=None, gt=0, le=60)

    @field_validator("signs")
    @classmethod
    def known_signs(cls, v: list[str]) -> list[str]:
        if set(v) - ALL_SIGNS:
            raise ValueError("Unknown sign.")
        return sorted(set(v))

    @field_validator("red_flags")
    @classmethod
    def known_flags(cls, v: list[str]) -> list[str]:
        if set(v) - set(RED_FLAGS):
            raise ValueError("Unknown red flag.")
        return sorted(set(v))

    def vitals(self) -> dict:
        return self.model_dump(
            include={
                "resp_rate",
                "spo2",
                "on_oxygen",
                "spo2_scale2",
                "systolic",
                "usual_systolic",
                "pulse",
                "temp",
                "acvpu",
            }
        )


class StudyIn(BaseModel):
    participant: str = Field(pattern=r"^P\d{2}$")
    task: str = Field(pattern=r"^(T\d{1,2}|sus)$")
    condition: Literal["evidence", "measurement", "sus"]
    answer: str = Field(max_length=40)
    confidence: int | None = Field(default=None, ge=1, le=5)
    millis: int = Field(ge=0, le=3_600_000)
