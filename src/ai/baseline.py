"""Serialización del baseline que consume la app."""
from src.models.prediction import Prediction


def prediction_to_baseline_entry(
    prediction: Prediction, quiniela_match_number: int | None
) -> dict:
    """Convierte una ``Prediction`` en la entrada del JSON de la app.

    Mantiene las claves existentes y añade ``quiniela_match_number``,
    ``factors`` y ``predicted_score`` para que la capa IA pueda razonar
    sobre la justificación del motor.
    """
    factors = dict(prediction.factors or {})

    entry = {
        "match_info": {
            "home_team": prediction.match.home_team.name,
            "away_team": prediction.match.away_team.name,
            "date": prediction.match.date.isoformat(),
        },
        "prediction": prediction.recommended_bet,
        "confidence": prediction.confidence,
        "probabilities": {
            "home": prediction.prob_home,
            "draw": prediction.prob_draw,
            "away": prediction.prob_away,
        },
        "factors": factors,
        "predicted_score": factors.get("predicted_score"),
    }

    if quiniela_match_number is not None:
        entry["quiniela_match_number"] = quiniela_match_number

    if "losilla_data" in factors:
        entry["losilla_data"] = factors["losilla_data"]

    return entry
