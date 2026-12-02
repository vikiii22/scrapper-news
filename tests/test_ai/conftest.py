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
