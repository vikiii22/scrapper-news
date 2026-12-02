"""Tests para los esquemas de la capa IA."""
import pytest
from pydantic import ValidationError

from src.ai.schemas import Adjustments, AnalysisOutcome, AnalysisResult, FinalPrediction


def _valid_payload():
    return {
        "match_id": "q1",
        "recommended_sign": "1",
        "confidence": 62,
        "adjustments": {"1": 3.0, "X": -1.5, "2": -1.5},
        "reasoning": "ok",
        "key_factors": [],
        "risks": [],
        "data_gaps": [],
    }


def test_analysis_result_accepts_aliases_and_rejects_bad_sign():
    result = AnalysisResult.model_validate(_valid_payload())

    assert result.adjustments.one == 3.0
    assert result.adjustments.model_dump(by_alias=True)["X"] == -1.5

    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(
            {**result.model_dump(by_alias=True), "recommended_sign": "3"}
        )


def test_analysis_result_rejects_out_of_range_confidence_and_extra_fields():
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate({**_valid_payload(), "confidence": 101})

    with pytest.raises(ValidationError):
        AnalysisResult.model_validate({**_valid_payload(), "unexpected": True})


def test_analysis_outcome_defaults():
    outcome = AnalysisOutcome(match_id="q1")

    assert outcome.result is None
    assert outcome.error is None
    assert outcome.latency_ms == 0
    assert outcome.sign_changed is False


def test_final_prediction_shape():
    final = FinalPrediction(
        match_id="q1",
        probabilities={"1": 50.0, "X": 30.0, "2": 20.0},
        prediction="1",
        confidence=50.0,
        ai_status="applied",
        adjustment_applied={"1": 0.0, "X": 0.0, "2": 0.0},
    )

    assert final.flags == []


def test_analysis_result_accepts_home_bias_audit_fields():
    result = AnalysisResult(
        match_id="q1",
        recommended_sign="1",
        confidence=60,
        adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
        reasoning="ok",
        home_bias_assessment="suspected",
        baseline_challenge="El visitante rinde mejor fuera.",
        data_evidence=["away_ppp 2.0"],
        prior_knowledge=["Elche compite bien fuera"],
        used_prior=True,
    )

    assert result.home_bias_assessment == "suspected"
    assert result.used_prior is True


def test_analysis_result_requires_challenge_when_bias_suspected():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
            home_bias_assessment="suspected",
            baseline_challenge="",
        )


def test_analysis_result_requires_prior_when_used_prior():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
            used_prior=True,
            prior_knowledge=[],
        )


def test_analysis_result_requires_used_prior_when_prior_present():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
            used_prior=False,
            prior_knowledge=["Elche compite fuera"],
        )


def test_analysis_result_requires_evidence_when_challenge_present():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
            home_bias_assessment="suspected",
            baseline_challenge="El visitante rinde mejor fuera.",
            data_evidence=[],
        )


def test_adjustments_require_zero_sum():
    with pytest.raises(ValidationError):
        Adjustments(one=1.0, draw=1.0, two=1.0)


def test_analysis_result_rejects_recommended_sign_as_lowest_adjustment():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="2",
            confidence=60,
            adjustments={"1": 3.0, "X": 3.0, "2": -6.0},
            reasoning="ok",
        )


def test_analysis_result_rejects_recommended_sign_not_highest():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 0.0, "X": -3.0, "2": 3.0},
            reasoning="ok",
        )


def test_analysis_result_defaults_new_audit_fields():
    result = AnalysisResult(
        match_id="q1",
        recommended_sign="1",
        confidence=60,
        adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
        reasoning="ok",
    )

    assert result.home_bias_assessment == "not_applicable"
    assert result.baseline_challenge == ""
    assert result.data_evidence == []
    assert result.prior_knowledge == []
    assert result.used_prior is False
