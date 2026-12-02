"""Tests del agregador determinista."""
import pytest

from src.ai.aggregator import aggregate


def test_aggregate_applies_weight_and_normalizes(baseline, outcome, quality, settings):
    final = aggregate(baseline, outcome, quality, settings)

    assert sum(final.probabilities.values()) == pytest.approx(100.0)
    assert final.prediction in {"1", "X", "2"}
    assert final.ai_status == "applied"


def test_aggregate_clamps_and_centers(baseline, extreme_outcome, quality, settings):
    final = aggregate(baseline, extreme_outcome, quality, settings)

    assert max(abs(v) for v in final.adjustment_applied.values()) <= (
        settings.adjustment_limit + 1e-9
    )
    assert sum(final.adjustment_applied.values()) == pytest.approx(0.0, abs=1e-9)


def test_aggregate_shrinks_when_debate_changed_sign(
    baseline, outcome, changed_sign_outcome, quality, settings
):
    normal = aggregate(baseline, outcome, quality, settings)
    changed = aggregate(baseline, changed_sign_outcome, quality, settings)

    assert abs(changed.probabilities["1"] - baseline["probabilities"]["1"]) < abs(
        normal.probabilities["1"] - baseline["probabilities"]["1"]
    )


def test_aggregate_skips_low_quality(baseline, outcome, low_quality, settings):
    final = aggregate(baseline, outcome, low_quality, settings)

    assert final.ai_status == "skipped"
    assert final.probabilities == baseline["probabilities"]


def test_aggregate_falls_back_on_failed_outcome(
    baseline, failed_outcome, quality, settings
):
    final = aggregate(baseline, failed_outcome, quality, settings)

    assert final.ai_status == "failed"
    assert final.probabilities == baseline["probabilities"]


def test_aggregate_rejects_malformed_baseline(outcome, quality, settings):
    malformed = {"probabilities": {"1": 50.0, "X": 30.0, "2": 0.0}}

    with pytest.raises(ValueError, match="sumar 100"):
        aggregate(malformed, outcome, quality, settings)
