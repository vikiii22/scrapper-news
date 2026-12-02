"""Tests para las señales de equipo y la calidad de datos."""
from datetime import datetime

import pytest

from src.ai.context import data_quality, rest_days, summarize_form, summarize_h2h


def test_summarize_form_uses_last_five_and_team_perspective(historical_matches):
    form = summarize_form("Home", historical_matches, last_n=5)

    assert form["matches_analyzed"] == 5
    assert form["form_last_5"] == ["W", "D", "L", "W", "W"]
    assert form["goals_for_avg_5"] == pytest.approx(1.6)


def test_summarize_form_respects_as_of_and_venue_filter(historical_matches):
    form = summarize_form(
        "Home",
        historical_matches,
        last_n=5,
        as_of=datetime(2026, 2, 15),
        venue_filter="home",
    )

    assert form["matches_analyzed"] == 5
    assert form["form_last_5"] == ["L", "W", "D", "W", "L"]


def test_summarize_h2h_counts_home_perspective(historical_matches):
    h2h = summarize_h2h("Home", "Away", historical_matches, last_n=5)

    assert h2h["home_wins"] + h2h["draws"] + h2h["away_wins"] == len(h2h["last_5"])
    assert h2h["last_5"] == ["1", "X", "2", "1", "1"]


def test_rest_days_returns_none_without_previous_match(historical_matches):
    assert rest_days("Unknown", datetime(2026, 3, 1), historical_matches) is None


def test_rest_days_uses_most_recent_match(historical_matches):
    assert rest_days("Home", datetime(2026, 3, 1), historical_matches) == 1


def test_data_quality_penalizes_missing_signals():
    quality = data_quality(
        has_odds=False,
        has_losilla=False,
        has_injuries=False,
        has_xg=False,
        matches_home=5,
        matches_away=5,
    )
    assert quality["score"] == pytest.approx(0.5)
    assert quality["score"] >= 0.4

    low = data_quality(
        has_odds=False,
        has_losilla=False,
        has_injuries=False,
        has_xg=False,
        matches_home=3,
        matches_away=3,
    )
    assert low["score"] < 0.4


def test_data_quality_adds_signals_and_warnings():
    quality = data_quality(
        has_odds=True,
        has_losilla=True,
        has_injuries=True,
        has_xg=True,
        matches_home=5,
        matches_away=5,
    )

    assert quality["score"] == pytest.approx(1.0)
    assert quality["warnings"] == []
