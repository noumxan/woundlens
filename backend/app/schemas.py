from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator, model_validator

from .nursing import (
    ACTIONS,
    ALLERGIES,
    COMPRESSION,
    DRESSINGS,
    EDGES,
    FACTORS,
    FLUID,
    ODOUR,
    SKIN,
    TISSUES,
    WOUND_TYPES,
)
from .safety import ALL_SIGNS, RED_FLAGS

Exudate = Literal["none", "light", "moderate", "heavy"]
Id = Annotated[int, Field(ge=1, le=2**31 - 1)]  # the largest number the database column holds


def _past(d: date) -> date:
    if not date(1900, 1, 1) <= d <= date.today():
        raise ValueError("Use a real date that is not in the future.")
    return d


def _no_control(s: str) -> str:
    if any(ord(c) < 32 and c not in "\n\r\t" or ord(c) == 127 for c in s):
        raise ValueError("Remove the hidden characters.")
    return s


PastDate = Annotated[date, AfterValidator(_past)]
Line = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[^\x00-\x1f\x7f]*$")
]
Notes = Annotated[str, Field(max_length=2000), AfterValidator(_no_control)]
Coord = Annotated[float, Field(ge=-20000, le=40000, allow_inf_nan=False)]
Point = tuple[Coord, Coord]


class PatientIn(BaseModel):
    code: str = Field(pattern=r"^WL-\d{4}$")
    name: Line
    birth_year: int = Field(ge=1900)

    @field_validator("birth_year")
    @classmethod
    def born(cls, v: int) -> int:
        if v > date.today().year:
            raise ValueError("The birth year is in the future.")
        return v


class EpisodeIn(BaseModel):
    site: Line
    started_on: PastDate


class BoundaryIn(BaseModel):
    polygon: list[Point] = Field(min_length=3, max_length=400)
    source: Literal["manual", "model", "model_edited"] = "manual"


class AreaIn(BaseModel):
    polygon: list[Point] = Field(min_length=3, max_length=400)
    corners: list[Point] = Field(min_length=4, max_length=4)
    width: int = Field(gt=0, le=20000)
    height: int = Field(gt=0, le=20000)


class TapIn(BaseModel):
    x: float = Field(ge=0, le=20000, allow_inf_nan=False)
    y: float = Field(ge=0, le=20000, allow_inf_nan=False)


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


def _known(values: list[str], allowed: dict, what: str) -> list[str]:
    if set(values) - set(allowed):
        raise ValueError(f"Unknown {what}.")
    return sorted(set(values))


class ProfileIn(BaseModel):
    """The wound and the person around it. Changes rarely."""

    type: str = "unknown"
    category: Literal["1", "2", "3", "4", "mucosal"] | None = None
    abpi: float | None = Field(default=None, ge=0.1, le=2.0)
    abpi_on: PastDate | None = None
    leg: bool = False
    factors: list[str] = Field(default=[], max_length=20)
    allergies: list[str] = Field(default=[], max_length=10)
    goal: Literal["heal", "comfort"] = "heal"
    dressing_days: int | None = Field(default=None, ge=1, le=14)

    @model_validator(mode="after")
    def check(self):
        _known([self.type], WOUND_TYPES, "wound type")
        self.factors = _known(self.factors, FACTORS, "risk factor")
        self.allergies = _known(self.allergies, ALLERGIES, "allergy")
        if self.category and self.type != "pressure":
            raise ValueError("A category is only for pressure ulcers.")
        return self


class BedIn(BaseModel):
    """What the wound looks like today, as the nurse judges it."""

    tissue: dict[str, int] = {}
    edges: str | None = None
    skin: list[str] = Field(default=[], max_length=10)
    odour: str | None = None
    fluid: str | None = None
    depth_mm: int | None = Field(default=None, ge=0, le=150)
    undermining_mm: int | None = Field(default=None, ge=0, le=150)

    @model_validator(mode="after")
    def check(self):
        _known(list(self.tissue), TISSUES, "tissue")
        self.tissue = {k: v for k, v in self.tissue.items() if v}
        if any(v < 0 for v in self.tissue.values()) or (self.tissue and sum(self.tissue.values()) != 100):
            raise ValueError("Tissue shares must add up to 100%.")
        self.skin = _known(self.skin, SKIN, "skin finding")
        for v, allowed, what in (
            (self.edges, EDGES, "edge"),
            (self.odour, ODOUR, "smell"),
            (self.fluid, FLUID, "fluid"),
        ):
            if v is not None:
                _known([v], allowed, what)
        return self


class CareIn(BaseModel):
    """What was done at this visit."""

    dressings: list[str] = Field(default=[], max_length=5)
    compression: str | None = None
    pain_during: int | None = Field(default=None, ge=0, le=10)
    actions: list[str] = Field(default=[], max_length=10)

    @model_validator(mode="after")
    def check(self):
        self.dressings = _known(self.dressings, DRESSINGS, "dressing")
        self.actions = _known(self.actions, ACTIONS, "action")
        if self.compression is not None:
            _known([self.compression], COMPRESSION, "compression")
        return self


class RecordIn(BaseModel):
    bed: BedIn = BedIn()
    care: CareIn = CareIn()


class StudyIn(BaseModel):
    participant: str = Field(pattern=r"^P\d{2}$")
    task: str = Field(pattern=r"^(T\d{1,2}|sus)$")
    condition: Literal["evidence", "measurement", "sus"]
    answer: str = Field(max_length=40)
    confidence: int | None = Field(default=None, ge=1, le=5)
    millis: int = Field(ge=0, le=3_600_000)
