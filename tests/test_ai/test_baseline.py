"""Tests para la serialización del baseline enriquecido."""
from datetime import datetime

from src.ai.baseline import prediction_to_baseline_entry
from src.models.match import Match, Team
from src.models.prediction import Prediction


def make_prediction(prob_home: float, prob_draw: float, prob_away: float) -> Prediction:
    match = Match(
        id=1,
        home_team=Team(id=10, name="Home"),
        away_team=Team(id=20, name="Away"),
        date=datetime(2026, 3, 21, 14, 0),
        league="La Liga",
    )
    return Prediction(
        match=match,
        prob_home=prob_home,
        prob_draw=prob_draw,
        prob_away=prob_away,
        recommended_bet="1",
        confidence=max(prob_home, prob_draw, prob_away),
        factors={},
    )


def test_baseline_entry_keeps_existing_fields_and_adds_factors():
    p = make_prediction(prob_home=48.2, prob_draw=27.1, prob_away=24.7)
    p.factors["predicted_score"] = "1-0"
    p.factors["losilla_data"] = {"jugados": {"1": 50}}

    entry = prediction_to_baseline_entry(p, 3)

    assert entry["quiniela_match_number"] == 3
    assert entry["probabilities"] == {"home": 48.2, "draw": 27.1, "away": 24.7}
    assert entry["factors"]["predicted_score"] == "1-0"
    assert entry["predicted_score"] == "1-0"
    assert entry["losilla_data"] == {"jugados": {"1": 50}}
    assert entry["match_info"] == {
        "home_team": "Home",
        "away_team": "Away",
        "date": "2026-03-21T14:00:00",
    }
