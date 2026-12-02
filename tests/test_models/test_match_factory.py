"""Tests para la factoría de partidos desde datos raw."""
from datetime import datetime

from src.analysis.predictor import PredictionEngine
from src.models.match import MatchStatus, match_from_raw


def _raw(**overrides):
    raw = {
        "id": 1,
        "home_team_name": "Home",
        "home_team_id": 10,
        "away_team_name": "Away",
        "away_team_id": 20,
        "date": "2026-02-01 20:00:00",
        "league": "La Liga",
        "home_score": 2,
        "away_score": 1,
    }
    raw.update(overrides)
    return raw


def test_match_from_raw_sets_finished_status_and_result():
    match = match_from_raw(_raw(), status=MatchStatus.FINISHED)

    assert match.status is MatchStatus.FINISHED
    assert match.result == "1"
    assert match.date == datetime(2026, 2, 1, 20, 0)
    assert match.home_team.name == "Home"
    assert match.away_team.id == 20


def test_match_from_raw_defaults_to_scheduled():
    match = match_from_raw(_raw())

    assert match.status is MatchStatus.SCHEDULED


def test_engine_counts_finished_history():
    history = [match_from_raw(_raw(), status=MatchStatus.FINISHED)]
    engine = PredictionEngine(history, [])

    assert engine._get_recent_team_metrics("Home")["matches_analyzed"] == 1
