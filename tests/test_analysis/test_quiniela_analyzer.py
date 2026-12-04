"""Tests para el analizador de quiniela."""
from src.analysis.quiniela import QuinielaAnalyzer
from src.models.prediction import Prediction


class FakePredictor:
    def predict(self, match, global_matches=None, losilla_percentages=None):
        return Prediction(
            match=match,
            prob_home=50.0,
            prob_draw=30.0,
            prob_away=20.0,
            recommended_bet="1",
            confidence=50.0,
            factors={},
        )


def test_generate_quiniela_bets_preserves_match_number():
    analyzer = QuinielaAnalyzer(predictor=FakePredictor())
    ticket = analyzer.generate_quiniela_bets(
        [{"numero": "3", "equipo_local": "Home", "equipo_visitante": "Away"}],
        [
            {
                "id": 1,
                "home_team_id": 10,
                "home_team_name": "Home",
                "away_team_id": 20,
                "away_team_name": "Away",
                "date": "2026-03-21T14:00:00",
                "league": "La Liga",
            }
        ],
    )

    assert ticket.bets[0].match_number == 3


def test_generate_quiniela_bets_uses_precomputed_normalized_names():
    analyzer = QuinielaAnalyzer(predictor=FakePredictor())
    ticket = analyzer.generate_quiniela_bets(
        [
            {
                "numero": "1",
                "equipo_local": "R. Santander",
                "equipo_visitante": "Deportivo",
                "equipo_local_normalizado": "Real Racing Club",
                "equipo_visitante_normalizado": "Deportivo La Coruña",
            }
        ],
        [
            {
                "id": 1,
                "home_team_id": 10,
                "home_team_name": "Real Racing Club",
                "away_team_id": 20,
                "away_team_name": "Deportivo La Coruña",
                "date": "2026-12-05T14:00:00",
                "league": "Segunda",
            }
        ],
    )

    assert ticket.bets[0].match_number == 1
