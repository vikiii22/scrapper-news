"""Tests para la configuración de la capa IA."""
import pytest

from src.ai.settings import AISettings


def test_settings_defaults_and_env_override():
    settings = AISettings.from_env({})

    assert settings.concurrency == 3
    assert settings.adjustment_limit == 6.0
    assert settings.max_deviation == 8.0

    overridden = AISettings.from_env(
        {"LLM_CONCURRENCY": "2", "AI_ADJUSTMENT_LIMIT": "5"}
    )

    assert overridden.concurrency == 2
    assert overridden.adjustment_limit == 5.0


def test_settings_rejects_invalid_values():
    with pytest.raises(ValueError):
        AISettings.from_env({"LLM_CONCURRENCY": "0"})

    with pytest.raises(ValueError):
        AISettings.from_env({"AI_MIN_DATA_QUALITY": "1.5"})


def test_settings_parses_booleans():
    assert AISettings.from_env({"AI_ENABLED": "false"}).enabled is False
    assert AISettings.from_env({"AI_ENABLED": "yes"}).enabled is True
