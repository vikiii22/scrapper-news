"""Prompts para los analistas de partido."""
import json


_SYSTEM_PROMPT = """\
Eres un analista de fútbol experto en La Quiniela. Analizas un único partido \
y propones un ajuste acotado sobre las probabilidades del motor determinista.

Reglas:
- No inventes datos. Usa solo el dossier; si falta algo, decláralo en data_gaps.
- Parte del baseline y justifica cualquier cambio.
- Cada ajuste por signo debe estar entre -6.0 y +6.0 (±6).
- La suma de los tres ajustes debe ser 0.0.
- No cambies el partido ni el match_id.
- Devuelve SOLO un objeto JSON válido, sin markdown ni texto adicional.

Schema exacto:
{
  "match_id": "q1",
  "recommended_sign": "1|X|2",
  "confidence": 0,
  "adjustments": {"1": 0.0, "X": 0.0, "2": 0.0},
  "reasoning": "explicación breve",
  "key_factors": ["..."],
  "risks": ["..."],
  "data_gaps": ["..."]
}
"""


def build_analysis_messages(dossier: dict) -> list[dict[str, str]]:
    """Construye los mensajes system/user para un dossier de partido."""
    dossier_json = json.dumps(dossier, ensure_ascii=False, indent=2)
    user_prompt = (
        "Analiza el siguiente partido y devuelve el JSON solicitado.\n\n"
        f"<dossier>\n{dossier_json}\n</dossier>"
    )
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
