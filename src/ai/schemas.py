"""Esquemas de entrada y salida de la capa IA."""
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Adjustments(BaseModel):
    """Ajustes por signo, con los nombres que usa el boleto."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    one: float = Field(alias="1")
    draw: float = Field(alias="X")
    two: float = Field(alias="2")


class AnalysisResult(BaseModel):
    """Salida validada de un analista para un partido."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    match_id: str
    recommended_sign: Literal["1", "X", "2"]
    confidence: float = Field(ge=0, le=100)
    adjustments: Adjustments
    reasoning: str = Field(min_length=1, max_length=1200)
    key_factors: list[str] = Field(default_factory=list, max_length=5)
    risks: list[str] = Field(default_factory=list, max_length=5)
    data_gaps: list[str] = Field(default_factory=list, max_length=5)
    revised: bool = False


@dataclass
class AnalysisOutcome:
    """Resultado de ejecutar un analista, con o sin éxito."""

    match_id: str
    result: AnalysisResult | None = None
    error: str | None = None
    latency_ms: int = 0
    sign_changed: bool = False


@dataclass
class FinalPrediction:
    """Predicción final tras la agregación determinista."""

    match_id: str
    probabilities: dict[str, float]
    prediction: str
    confidence: float
    ai_status: str
    adjustment_applied: dict[str, float]
    flags: list[str] = field(default_factory=list)
