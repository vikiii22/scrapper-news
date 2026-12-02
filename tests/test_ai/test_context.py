"""Tests para las señales de equipo y la calidad de datos."""
from datetime import datetime
import json

import pytest

from src.ai.context import (
    build_dossiers,
    data_quality,
    home_bias_check,
    load_context_data,
    rest_days,
    summarize_form,
    summarize_h2h,
)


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


def test_build_dossiers_keeps_quiniela_order_and_baseline(context_data, settings):
    dossiers = build_dossiers(context_data, settings)

    assert [d["match_id"] for d in dossiers] == ["q1", "q2"]
    assert dossiers[0]["baseline"]["probabilities"] == {
        "1": 48.2,
        "X": 27.1,
        "2": 24.7,
    }
    assert dossiers[0]["data_quality"]["score"] >= 0.4
    assert dossiers[0]["home_team"]["name"] == "Home"
    assert dossiers[0]["league"] == "La Liga"


def test_build_dossiers_rejects_duplicate_numbers(context_data, settings):
    context_data.quiniela.append(dict(context_data.quiniela[0]))

    with pytest.raises(ValueError, match="duplicado"):
        build_dossiers(context_data, settings)


def test_build_dossiers_requires_match_number(context_data, settings):
    context_data.baseline[0].pop("quiniela_match_number")

    with pytest.raises(ValueError, match="quiniela_match_number"):
        build_dossiers(context_data, settings)


def test_load_context_data_reports_missing_baseline(tmp_path):
    with pytest.raises(FileNotFoundError, match="python main.py analyze"):
        load_context_data(tmp_path / "missing.json", tmp_path, loader=lambda name: [])


def test_load_context_data_reads_baseline(tmp_path):
    baseline = [
        {
            "match_info": {
                "home_team": "Home",
                "away_team": "Away",
                "date": "2026-03-01T14:00:00",
            },
            "probabilities": {"home": 48.2, "draw": 27.1, "away": 24.7},
            "quiniela_match_number": 1,
        }
    ]
    path = tmp_path / "predictions.json"
    path.write_text(json.dumps(baseline), encoding="utf-8")

    data = load_context_data(path, tmp_path, loader=lambda name: [])

    assert data.baseline[0]["quiniela_match_number"] == 1
    assert data.quiniela == []
    assert data.news == {}


def test_load_context_data_rejects_empty_baseline(tmp_path):
    path = tmp_path / "predictions.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="vacío"):
        load_context_data(path, tmp_path, loader=lambda name: [])


def test_build_dossiers_rejects_baseline_quiniela_mismatch(context_data, settings):
    context_data.quiniela[0]["equipo_local_normalizado"] = "Otro Equipo"

    with pytest.raises(ValueError, match="no coincide"):
        build_dossiers(context_data, settings)


def test_home_bias_check_flags_home_favorite_against_strong_visitor():
    check = home_bias_check(
        {"probabilities": {"1": 40.0, "X": 32.0, "2": 28.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "high"
    assert check["baseline_home_gap"] == pytest.approx(8.0)
    assert check["venue_edge"] == pytest.approx(-1.0)
    assert check["sample_ok"] is True


def test_home_bias_check_medium_when_home_gap_is_large():
    check = home_bias_check(
        {"probabilities": {"1": 50.0, "X": 25.0, "2": 25.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "medium"


def test_home_bias_check_low_when_baseline_does_not_favor_home():
    check = home_bias_check(
        {"probabilities": {"1": 30.0, "X": 40.0, "2": 30.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "low"


def test_home_bias_check_marks_short_samples():
    check = home_bias_check(
        {"probabilities": {"1": 40.0, "X": 32.0, "2": 28.0}},
        {"points_per_match": 1.0, "matches_analyzed": 3},
        {"points_per_match": 2.0, "matches_analyzed": 4},
    )

    assert check["sample_ok"] is False


def test_home_bias_check_low_without_venue_samples():
    check = home_bias_check(
        {"probabilities": {"1": 40.0, "X": 32.0, "2": 28.0}},
        {"points_per_match": 0.0, "matches_analyzed": 0},
        {"points_per_match": 0.0, "matches_analyzed": 0},
    )

    assert check["risk"] == "low"
    assert check["away_ppp"] == 0.0


def test_home_bias_check_low_when_home_has_no_venue_sample():
    check = home_bias_check(
        {"probabilities": {"1": 40.0, "X": 32.0, "2": 28.0}},
        {"points_per_match": 0.0, "matches_analyzed": 0},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "low"


def test_home_bias_check_low_without_baseline_probabilities():
    check = home_bias_check(
        {"probabilities": {"1": 0.0, "X": 0.0, "2": 0.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "low"
    assert check["baseline_home_favored"] is False


def test_build_dossiers_includes_home_bias_check(context_data, settings):
    dossier = build_dossiers(context_data, settings)[0]

    check = dossier["home_bias_check"]
    assert {
        "baseline_home_favored",
        "venue_edge",
        "risk",
        "sample_ok",
    } <= set(check)
