"""Fixtures compartidos para los tests de la capa IA."""
import pytest

from src.ai.settings import AISettings


@pytest.fixture
def settings():
    return AISettings(
        model="test-model",
        concurrency=2,
        adjustment_limit=6.0,
        max_deviation=8.0,
        weight=0.7,
        min_data_quality=0.4,
        debate_rounds=1,
    )


@pytest.fixture
def historical_matches():
    return [
        {
            "id": 1,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 1,
            "date": "2026-01-10T20:00:00",
        },
        {
            "id": 2,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 1,
            "away_score": 0,
            "date": "2026-01-17T20:00:00",
        },
        {
            "id": 3,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 0,
            "date": "2026-01-24T20:00:00",
        },
        {
            "id": 4,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 3,
            "away_score": 1,
            "date": "2026-01-31T20:00:00",
        },
        {
            "id": 5,
            "home_team_name": "Away",
            "away_team_name": "Home",
            "home_score": 0,
            "away_score": 2,
            "date": "2026-02-07T20:00:00",
        },
        {
            "id": 6,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 2,
            "date": "2026-02-14T20:00:00",
        },
        {
            "id": 7,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 1,
            "away_score": 1,
            "date": "2026-02-21T20:00:00",
        },
        {
            "id": 8,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 2,
            "away_score": 0,
            "date": "2026-02-28T20:00:00",
        },
    ]


@pytest.fixture
def context_data(historical_matches):
    from src.ai.context import ContextData

    baseline = [
        {
            "match_info": {
                "home_team": "Home",
                "away_team": "Away",
                "date": "2026-03-01T14:00:00",
            },
            "prediction": "1",
            "confidence": 48.2,
            "probabilities": {"home": 48.2, "draw": 27.1, "away": 24.7},
            "quiniela_match_number": 1,
            "factors": {"predicted_score": "1-0"},
            "losilla_data": {"jugados": {"1": 50}},
        },
        {
            "match_info": {
                "home_team": "Home",
                "away_team": "Away",
                "date": "2026-03-02T14:00:00",
            },
            "prediction": "1",
            "confidence": 48.2,
            "probabilities": {"home": 48.2, "draw": 27.1, "away": 24.7},
            "quiniela_match_number": 2,
            "factors": {"predicted_score": "1-0"},
        },
    ]
    quiniela = [
        {
            "numero": "1",
            "equipo_local": "Home",
            "equipo_visitante": "Away",
            "equipo_local_normalizado": "Home",
            "equipo_visitante_normalizado": "Away",
        },
        {
            "numero": "2",
            "equipo_local": "Home",
            "equipo_visitante": "Away",
            "equipo_local_normalizado": "Home",
            "equipo_visitante_normalizado": "Away",
        },
    ]
    standings = [
        {
            "position": 1,
            "team_name": "Home",
            "points": 50,
            "matches_played": 25,
            "wins": 15,
            "draws": 5,
            "losses": 5,
            "goals_for": 40,
            "goals_against": 20,
        },
        {
            "position": 2,
            "team_name": "Away",
            "points": 40,
            "matches_played": 25,
            "wins": 11,
            "draws": 7,
            "losses": 7,
            "goals_for": 30,
            "goals_against": 25,
        },
    ]
    return ContextData(
        baseline=baseline,
        quiniela=quiniela,
        standings=standings,
        historical_matches=historical_matches,
        news={},
        global_matches=[],
        league_by_team={"Home": "La Liga", "Away": "La Liga"},
    )
