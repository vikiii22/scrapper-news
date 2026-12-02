"""Configuración de la capa de analistas IA local."""
from dataclasses import dataclass
import os
from typing import Mapping


_TRUE_VALUES = {"true", "1", "yes", "y", "on"}
_FALSE_VALUES = {"false", "0", "no", "n", "off"}


def _parse_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    raise ValueError(f"Valor booleano no válido: {value!r}")


def _parse_int(name: str, value: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} debe ser un entero: {value!r}") from exc


def _parse_float(name: str, value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} debe ser un número: {value!r}") from exc


@dataclass(frozen=True)
class AISettings:
    """Parámetros de la capa IA, con defaults seguros."""

    enabled: bool = True
    base_url: str = "http://localhost:11434/v1"
    model: str = ""
    api_key: str = "ollama"
    timeout_seconds: float = 180.0
    max_retries: int = 2
    temperature: float = 0.2
    max_tokens: int = 800
    concurrency: int = 3
    num_ctx: int = 4096
    weight: float = 0.7
    adjustment_limit: float = 6.0
    max_deviation: float = 8.0
    min_data_quality: float = 0.4
    debate_rounds: int = 1
    seed: int = 42

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "AISettings":
        """Construye la configuración desde variables de entorno."""
        values = os.environ if env is None else env

        settings = cls(
            enabled=_parse_bool(values.get("AI_ENABLED", "true")),
            base_url=values.get("LLM_BASE_URL", cls.base_url),
            model=values.get("LLM_MODEL", cls.model),
            api_key=values.get("LLM_API_KEY", cls.api_key),
            timeout_seconds=_parse_float(
                "LLM_TIMEOUT_SECONDS",
                values.get("LLM_TIMEOUT_SECONDS", str(cls.timeout_seconds)),
            ),
            max_retries=_parse_int(
                "LLM_MAX_RETRIES",
                values.get("LLM_MAX_RETRIES", str(cls.max_retries)),
            ),
            temperature=_parse_float(
                "LLM_TEMPERATURE",
                values.get("LLM_TEMPERATURE", str(cls.temperature)),
            ),
            max_tokens=_parse_int(
                "LLM_MAX_TOKENS",
                values.get("LLM_MAX_TOKENS", str(cls.max_tokens)),
            ),
            concurrency=_parse_int(
                "LLM_CONCURRENCY",
                values.get("LLM_CONCURRENCY", str(cls.concurrency)),
            ),
            num_ctx=_parse_int(
                "LLM_NUM_CTX",
                values.get("LLM_NUM_CTX", str(cls.num_ctx)),
            ),
            weight=_parse_float(
                "AI_WEIGHT", values.get("AI_WEIGHT", str(cls.weight))
            ),
            adjustment_limit=_parse_float(
                "AI_ADJUSTMENT_LIMIT",
                values.get("AI_ADJUSTMENT_LIMIT", str(cls.adjustment_limit)),
            ),
            max_deviation=_parse_float(
                "AI_MAX_DEVIATION",
                values.get("AI_MAX_DEVIATION", str(cls.max_deviation)),
            ),
            min_data_quality=_parse_float(
                "AI_MIN_DATA_QUALITY",
                values.get("AI_MIN_DATA_QUALITY", str(cls.min_data_quality)),
            ),
            debate_rounds=_parse_int(
                "AI_DEBATE_ROUNDS",
                values.get("AI_DEBATE_ROUNDS", str(cls.debate_rounds)),
            ),
            seed=_parse_int("AI_SEED", values.get("AI_SEED", str(cls.seed))),
        )
        settings._validate()
        return settings

    def _validate(self) -> None:
        if self.concurrency < 1:
            raise ValueError("LLM_CONCURRENCY debe ser >= 1")
        if self.adjustment_limit <= 0:
            raise ValueError("AI_ADJUSTMENT_LIMIT debe ser > 0")
        if self.max_deviation <= 0:
            raise ValueError("AI_MAX_DEVIATION debe ser > 0")
        if not 0 <= self.min_data_quality <= 1:
            raise ValueError("AI_MIN_DATA_QUALITY debe estar en [0, 1]")
        if not 0 <= self.weight <= 1:
            raise ValueError("AI_WEIGHT debe estar en [0, 1]")
        if self.debate_rounds < 0:
            raise ValueError("AI_DEBATE_ROUNDS debe ser >= 0")
