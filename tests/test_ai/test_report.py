"""Tests del informe de jornada y de la escritura de salidas."""
import json

from src.ai.report import build_match_record, build_report, write_outputs
from src.ai.schemas import AnalysisOutcome


def test_report_counts_statuses_and_discrepancies(finals, outcomes, dossiers, settings):
    report = build_report(45, settings, outcomes, finals, dossiers, elapsed_seconds=12.5)

    assert report["matches_total"] == len(finals)
    assert report["applied"] + report["skipped"] + report["failed"] == len(finals)
    assert report["model"] == settings.model
    assert "discrepancies" in report


def test_write_outputs_does_not_overwrite_baseline(tmp_path, records, report):
    app_api = tmp_path / "app" / "api"
    processed = tmp_path / "data" / "processed"
    app_api.mkdir(parents=True)
    baseline = app_api / "predictions.json"
    baseline.write_text('{"keep": true}', encoding="utf-8")

    paths = write_outputs(records, report, app_api, processed)

    assert baseline.read_text(encoding="utf-8") == '{"keep": true}'
    assert paths[0].name == "predictions_ai.json"
    assert paths[1].name == "upcoming_match_predictions_ai.json"
    assert paths[2].name == "ai_jornada_report.json"
    assert json.loads(paths[0].read_text(encoding="utf-8"))


def test_record_keeps_original_and_revised(dossiers, outcomes, finals):
    revised_result = outcomes[0].result.model_copy(
        update={"recommended_sign": "X", "revised": True}
    )
    revised = AnalysisOutcome(
        match_id="q1",
        result=revised_result,
        sign_changed=True,
    )

    record = build_match_record(
        dossiers[0], revised, finals[0], original_outcome=outcomes[0]
    )

    assert record["ai_analysis"]["recommended_sign"] == "1"
    assert record["debate"]["revised_analysis"]["recommended_sign"] == "X"


def test_record_includes_home_bias_audit(dossiers, outcomes, finals):
    dossier = {
        **dossiers[0],
        "home_bias_check": {"risk": "high", "sample_ok": False},
    }
    result = outcomes[0].result.model_copy(
        update={
            "home_bias_assessment": "suspected",
            "baseline_challenge": "El visitante rinde mejor fuera.",
            "used_prior": True,
            "prior_knowledge": ["Elche compite fuera"],
        }
    )
    outcome = AnalysisOutcome(match_id="q1", result=result)

    record = build_match_record(
        dossier, outcome, finals[0], original_outcome=outcome
    )

    assert record["home_bias_check"]["risk"] == "high"
    assert record["home_bias_assessment"] == "suspected"
    assert record["baseline_challenge"].startswith("El visitante")
    assert record["used_prior"] is True
    assert record["prior_knowledge"] == ["Elche compite fuera"]


def test_report_warns_prior_with_sufficient_sample(
    dossiers, outcomes, finals, settings
):
    dossier = {
        **dossiers[0],
        "home_bias_check": {"risk": "low", "sample_ok": True},
    }
    result = outcomes[0].result.model_copy(
        update={
            "used_prior": True,
            "prior_knowledge": ["Elche compite fuera"],
        }
    )
    outcome = AnalysisOutcome(match_id="q1", result=result)

    report = build_report(
        46,
        settings,
        [outcome],
        [finals[0]],
        [dossier],
        elapsed_seconds=1.0,
    )

    assert any("prior" in warning.lower() for warning in report["warnings"])
