"""Utilidades para extraer JSON de respuestas de modelos."""
import json
import re


def extract_json(text: str) -> dict:
    """Extrae el primer objeto JSON de ``text``.

    Acepta JSON puro, bloques de markdown y respuestas con prosa alrededor.
    Lanza ``ValueError`` si no hay un objeto JSON válido.
    """
    cleaned = text.strip()

    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No se encontró un objeto JSON en la respuesta")

    candidate = cleaned[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("El JSON extraído debe ser un objeto")

    return data
