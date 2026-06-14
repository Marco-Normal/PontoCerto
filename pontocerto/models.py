from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, field_validator

WEIGHT_KEYS = ("footfall", "demographics", "competition", "context_fit")

class Candidate(BaseModel):
    name: str
    lat: float
    lon: float
    address: str = ""

class TargetPersona(BaseModel):
    summary: str
    age_range: tuple[int, int]
    income_bracket: Literal["baixa", "media", "media_alta", "alta"]
    density_preference: Literal["baixa", "media", "alta"]

class ScoringModel(BaseModel):
    business_type: str
    target_persona: TargetPersona
    catchment_radius_m: int
    weights: dict[str, float]
    competition_stance: Literal["threat", "demand"]
    category_keywords: list[str]
    context_categories: list[str]
    rationale: str = ""
    zoning_intensity: Literal["baixa", "media", "alta"] = "media"

    @field_validator("catchment_radius_m")
    @classmethod
    def _clamp_radius(cls, v: int) -> int:
        return max(150, min(1500, int(v)))

    @field_validator("weights")
    @classmethod
    def _check_and_normalize(cls, v: dict[str, float]) -> dict[str, float]:
        if set(v) != set(WEIGHT_KEYS):
            raise ValueError(f"weights keys must be {WEIGHT_KEYS}, got {sorted(v)}")
        total = sum(v.values())
        if total <= 0:
            raise ValueError("weights must sum to a positive number")
        return {k: v[k] / total for k in WEIGHT_KEYS}

class SignalScores(BaseModel):
    footfall: float
    demographics: float
    competition: float
    context_fit: float

class ScoredCandidate(BaseModel):
    candidate: Candidate
    signals: SignalScores
    contributions: dict[str, float]
    composite: float
    zoning: "ZoningAssessment | None" = None
