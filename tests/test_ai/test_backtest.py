"""Tests de métricas, clasificación as-of y walk-forward del backtest."""
from datetime import datetime
import math

import pytest

from src.ai.backtest import (
    build_standings_as_of,
    compute_metrics,
    walk_forward_baseline,
)


def test_compute_metrics_known_values():
    probs = [{"1": 60, "X": 25, "2": 15}, {"1": 20, "X": 30, "2": 50}]

    metrics = compute_metrics(probs, ["1", "2"])

    assert metrics.accuracy == 1.0
    assert metrics.log_loss == pytest.approx(-(math.log(0.6) + math.log(0.5)) / 2)
    assert metrics.brier == pytest.approx(
        ((0.4**2 + 0.25**2 + 0.15**2) + (0.2**2 + 0.3**2 + 0.5**2)) / 2
    )


def test_build_standings_as_of_excludes_future_matches(matches_raw):
    standings = build_standings_as_of(matches_raw, datetime(2026, 3, 1))

    assert all(row["matches_played"] >= 1 for row in standings)
    assert standings[0]["position"] == 1


def test_walk_forward_baseline_uses_only_prior_matches(matches_raw):
    rows = walk_forward_baseline(matches_raw, min_history=2)

    assert len(rows) == 2
    assert set(rows[0]) >= {"date", "home", "away", "probs", "result"}
    assert rows[0]["result"] == "2"


def test_walk_forward_baseline_skips_insufficient_history(matches_raw):
    assert walk_forward_baseline(matches_raw, min_history=20) == []


def test_compute_metrics_rejects_length_mismatch():
    with pytest.raises(ValueError, match="longitud"):
        compute_metrics([{"1": 100, "X": 0, "2": 0}], ["1", "2"])
