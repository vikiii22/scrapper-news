"""Tests del pipeline y del comando analyze-ai."""
from dataclasses import replace

import pytest

from src.ai import pipeline


def test_dry_run_builds_dossiers_without_client(
    tmp_path, monkeypatch, context_data, settings
):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)

    result = pipeline.run_pipeline(
        tmp_path / "baseline.json",
        tmp_path / "app" / "api",
        tmp_path / "data" / "processed",
        settings,
        dry_run=True,
        limit=2,
    )

    assert result["dry_run"] is True
    assert len(result["dossiers"]) == 2


def test_pipeline_end_to_end_with_fake_client(
    tmp_path, monkeypatch, context_data, fake_client, settings
):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)

    result = pipeline.run_pipeline(
        tmp_path / "baseline.json",
        tmp_path / "app" / "api",
        tmp_path / "data" / "processed",
        settings,
        client=fake_client,
        limit=2,
    )

    assert (tmp_path / "app" / "api" / "predictions_ai.json").exists()
    assert (
        tmp_path / "data" / "processed" / "upcoming_match_predictions_ai.json"
    ).exists()
    assert (tmp_path / "data" / "processed" / "ai_jornada_report.json").exists()
    assert result["report"]["matches_total"] == 2


def test_pipeline_warns_when_jornada_is_incomplete(
    tmp_path, monkeypatch, context_data, fake_client, settings
):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)

    result = pipeline.run_pipeline(
        tmp_path / "baseline.json",
        tmp_path / "app" / "api",
        tmp_path / "data" / "processed",
        settings,
        client=fake_client,
    )

    assert any("15" in warning for warning in result["report"]["warnings"])


def test_pipeline_rejects_disabled_or_unconfigured(tmp_path, context_data, settings):
    with pytest.raises(ValueError):
        pipeline.run_pipeline(
            tmp_path / "baseline.json",
            tmp_path / "app" / "api",
            tmp_path / "data" / "processed",
            replace(settings, enabled=False),
        )

    with pytest.raises(ValueError):
        pipeline.run_pipeline(
            tmp_path / "baseline.json",
            tmp_path / "app" / "api",
            tmp_path / "data" / "processed",
            replace(settings, model=""),
        )
