"""Tests para los prompts y la ejecución de los analistas."""
import pytest

from src.ai.analyst import run_analyses
from src.ai.client import LLMConnectionError
from src.ai.prompts import build_analysis_messages


def test_analysis_prompt_contains_constraints_and_dossier(dossier):
    messages = build_analysis_messages(dossier)

    system = messages[0]["content"]
    assert "no inventes" in system.lower()
    assert "±6" in system or "6.0" in system
    assert '"recommended_sign": "1|X|2"' not in system
    assert "home_bias_check" in system
    assert "baseline_challenge" in system
    assert "prior_knowledge" in system
    assert "used_prior" in system
    assert "home_bias_assessment" in system
    assert "No copies los valores de ejemplo" in system
    assert "Elche" not in system
    assert "no uses \"high\"/\"medium\"" in system
    assert "Responde siempre en español" in system
    assert dossier["match_id"] in messages[1]["content"]
    assert "<dossier>" in messages[1]["content"]
    assert "</dossier>" in messages[1]["content"]


def test_run_analyses_preserves_order_and_validates(dossiers, fake_client, settings):
    outcomes = run_analyses(dossiers, fake_client, settings)

    assert [o.match_id for o in outcomes] == [d["match_id"] for d in dossiers]
    assert all(o.result is not None for o in outcomes)
    assert all(o.error is None for o in outcomes)
    assert all(o.latency_ms >= 0 for o in outcomes)


def test_run_analyses_marks_invalid_json_as_error(dossiers, bad_client, settings):
    outcomes = run_analyses(dossiers, bad_client, settings)

    assert outcomes[0].result is None
    assert "invalid" in outcomes[0].error.lower()


def test_run_analyses_marks_mismatched_match_id_as_error(
    dossiers, wrong_id_client, settings
):
    outcomes = run_analyses(dossiers, wrong_id_client, settings)

    assert outcomes[0].result is None
    assert "match_id" in outcomes[0].error


def test_run_analyses_respects_concurrency(dossiers, tracking_client, settings):
    run_analyses(dossiers, tracking_client, settings)

    assert tracking_client.max_concurrent <= settings.concurrency


def test_run_analyses_degrades_timeout_to_failed_match(
    dossiers, timeout_client, settings
):
    outcomes = run_analyses(dossiers, timeout_client, settings)

    assert outcomes[0].result is None
    assert "timeout" in outcomes[0].error.lower()


def test_run_analyses_repairs_invalid_json_once(
    dossiers, repair_client, settings
):
    outcomes = run_analyses(dossiers[:1], repair_client, settings)

    assert outcomes[0].result is not None
    assert repair_client.calls == 2


def test_run_analyses_repairs_schema_validation_once(
    dossiers, schema_repair_client, settings
):
    outcomes = run_analyses(dossiers[:1], schema_repair_client, settings)

    assert outcomes[0].result is not None
    assert schema_repair_client.calls == 2


def test_run_analyses_propagates_connection_error(
    dossiers, connection_error_client, settings
):
    with pytest.raises(LLMConnectionError):
        run_analyses(dossiers, connection_error_client, settings)


def test_run_analyses_degrades_invalid_home_bias_fields(dossiers, settings):
    class InvalidAuditClient:
        def chat_json(self, system, user):
            return {
                "match_id": dossiers[0]["match_id"],
                "recommended_sign": "1",
                "confidence": 60,
                "adjustments": {"1": 3.0, "X": -1.5, "2": -1.5},
                "reasoning": "ok",
                "home_bias_assessment": "suspected",
                "baseline_challenge": "",
            }

    outcomes = run_analyses(dossiers[:1], InvalidAuditClient(), settings)

    assert outcomes[0].result is None
    assert "baseline_challenge" in outcomes[0].error
