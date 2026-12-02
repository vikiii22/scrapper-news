"""Tests para la ronda de contraste entre analistas."""
import json

from src.ai.debate import build_digest, run_debate
from src.ai.schemas import AnalysisOutcome, AnalysisResult


def test_digest_is_short_and_has_no_dossiers(outcomes):
    digest = build_digest(outcomes)

    assert len(digest) == len(outcomes)
    assert "baseline" not in digest[0]
    assert len(digest[0]["reasoning"]) <= 200
    assert digest[0]["match_id"] == "q1"
    assert "adjustments" in digest[0]


def test_digest_truncates_long_reasoning():
    outcome = AnalysisOutcome(
        match_id="q1",
        result=AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 1.0, "X": -0.5, "2": -0.5},
            reasoning="x" * 500,
        ),
    )

    digest = build_digest([outcome])

    assert len(digest[0]["reasoning"]) == 200


def test_debate_marks_revised_and_updates_result(
    dossiers, outcomes, revising_client, settings
):
    revised = run_debate(dossiers, outcomes, revising_client, settings)

    assert revised[0].result.revised is True
    assert revised[0].result.recommended_sign == "X"
    assert revised[0].sign_changed is True


def test_debate_failure_keeps_original(dossiers, outcomes, bad_client, settings):
    revised = run_debate(dossiers, outcomes, bad_client, settings)

    assert revised[0].result == outcomes[0].result


def test_debate_disabled_makes_no_calls(
    dossiers, outcomes, tracking_client, settings_no_debate
):
    run_debate(dossiers, outcomes, tracking_client, settings_no_debate)

    assert tracking_client.calls == 0


def test_debate_digest_excludes_own_match(dossiers, outcomes, settings):
    seen = {}

    def context_from_prompt(user):
        start = user.find("<contexto>") + len("<contexto>")
        end = user.find("</contexto>")
        return json.loads(user[start:end].strip())

    class CapturingClient:
        def chat_json(self, system, user):
            context = context_from_prompt(user)
            seen[context["tu_analisis"]["match_id"]] = context
            return context["tu_analisis"]

    run_debate(dossiers, outcomes, CapturingClient(), settings)

    assert seen["q1"]["digest"]
    assert all(
        item["match_id"] != "q1" for item in seen["q1"]["digest"]
    )
    assert all(
        item["match_id"] != "q2" for item in seen["q2"]["digest"]
    )
    assert "home_bias_check" in seen["q1"]
    assert "baseline_challenge" in seen["q1"]
