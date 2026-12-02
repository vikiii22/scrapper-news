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
