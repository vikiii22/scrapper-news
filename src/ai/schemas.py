"""Esquemas de entrada y salida de la capa IA."""
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Adjustments(BaseModel):
    """Ajustes por signo, con los nombres que usa el boleto."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    one: float = Field(alias="1")
    draw: float = Field(alias="X")
    two: float = Field(alias="2")

    @model_validator(mode="after")
    def _require_zero_sum(self) -> "Adjustments":
        total = self.one + self.draw + self.two
        if abs(total) > 0.01:
            raise ValueError("La suma de los ajustes debe ser 0.0")
        return self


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
    home_bias_assessment: Literal[
        "justified", "suspected", "not_applicable"
    ] = "not_applicable"
    baseline_challenge: str = Field(default="", max_length=500)
    data_evidence: list[str] = Field(default_factory=list, max_length=5)
    prior_knowledge: list[str] = Field(default_factory=list, max_length=3)
    used_prior: bool = False

    @model_validator(mode="after")
    def _validate_home_bias_audit(self) -> "AnalysisResult":
        if (
            self.home_bias_assessment == "suspected"
            and not self.baseline_challenge.strip()
        ):
            raise ValueError(
                "baseline_challenge es obligatorio si "
                "home_bias_assessment='suspected'"
            )
        if self.used_prior and not self.prior_knowledge:
            raise ValueError(
                "prior_knowledge es obligatorio si used_prior=True"
            )
        if self.prior_knowledge and not self.used_prior:
            raise ValueError(
                "used_prior debe ser True si prior_knowledge no está vacío"
            )
        if self.baseline_challenge.strip() and not self.data_evidence:
            raise ValueError(
                "data_evidence es obligatorio si baseline_challenge no está vacío"
            )
        values = {
            "1": self.adjustments.one,
            "X": self.adjustments.draw,
            "2": self.adjustments.two,
        }
        recommended = values[self.recommended_sign]
        others = [
            value for sign, value in values.items() if sign != self.recommended_sign
        ]
        if recommended < max(others):
            raise ValueError(
                "El ajuste del signo recomendado debe ser el mayor o estar empatado"
            )
        return self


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
