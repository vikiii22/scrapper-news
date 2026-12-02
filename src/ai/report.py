"""Informe de la jornada y escritura de las salidas de la capa IA."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path


def build_match_record(dossier: dict, outcome, final, original_outcome=None) -> dict:
    """Combina el dossier, el análisis original, el revisado y la predicción final."""
    result = outcome.result
    original_result = (original_outcome or outcome).result
    debate = None
    if result is not None and (result.revised or outcome.sign_changed):
        debate = {
            "revised": result.revised,
            "sign_changed": outcome.sign_changed,
            "revised_analysis": result.model_dump(by_alias=True),
            "latency_ms": outcome.latency_ms,
        }

    return {
        "match_info": {
            "home_team": dossier["home_team"]["name"],
            "away_team": dossier["away_team"]["name"],
            "date": dossier.get("match_date"),
        },
        "quiniela_match_number": dossier.get("quiniela_number"),
        "baseline": dossier.get("baseline"),
        "ai_analysis": (
            original_result.model_dump(by_alias=True) if original_result else None
        ),
        "debate": debate,
        "error": outcome.error,
        "final_probabilities": final.probabilities,
        "final_prediction": final.prediction,
        "final_confidence": final.confidence,
        "data_quality": dossier.get("data_quality"),
        "flags": final.flags,
        "ai_status": final.ai_status,
        "home_bias_check": dossier.get("home_bias_check"),
        "home_bias_assessment": (
            original_result.home_bias_assessment if original_result else None
        ),
        "baseline_challenge": (
            original_result.baseline_challenge if original_result else None
        ),
        "used_prior": original_result.used_prior if original_result else None,
        "prior_knowledge": (
            original_result.prior_knowledge if original_result else None
        ),
    }


def _match_summary(dossier: dict, outcome, final, original_outcome=None) -> dict:
    baseline = dossier.get("baseline") or {}
    original = (original_outcome or outcome).result
    revised = outcome.result
    return {
        "match_id": outcome.match_id,
        "quiniela_number": dossier.get("quiniela_number"),
        "home_team": dossier["home_team"]["name"],
        "away_team": dossier["away_team"]["name"],
        "baseline_prediction": baseline.get("recommended"),
        "original_prediction": original.recommended_sign if original else None,
        "revised_prediction": revised.recommended_sign if revised else None,
        "final_prediction": final.prediction,
        "final_confidence": final.confidence,
        "ai_status": final.ai_status,
        "flags": final.flags,
        "data_quality": (dossier.get("data_quality") or {}).get("score"),
        "error": outcome.error,
        "home_bias_risk": (dossier.get("home_bias_check") or {}).get("risk"),
        "home_bias_assessment": (
            original.home_bias_assessment if original else None
        ),
        "used_prior": original.used_prior if original else None,
    }


def build_report(
    jornada,
    settings,
    outcomes,
    finals,
    dossiers,
    elapsed_seconds: float = 0.0,
    original_outcomes=None,
) -> dict:
    """Construye el informe de la jornada con contadores y discrepancias."""
    finals_by_match = {final.match_id: final for final in finals}
    originals_by_match = {
        outcome.match_id: outcome
        for outcome in (original_outcomes if original_outcomes is not None else outcomes)
    }
    counters = {"applied": 0, "skipped": 0, "failed": 0}
    discrepancies = []
    dudosos = []
    warnings = []
    matches = []

    if len(dossiers) != 15:
        warnings.append(f"solo {len(dossiers)} de 15 partidos")

    for dossier in dossiers:
        for warning in (dossier.get("data_quality") or {}).get("warnings", []):
            warnings.append(f"{dossier.get('match_id')}: {warning}")

    for dossier in dossiers:
        original = originals_by_match.get(dossier.get("match_id"))
        sample_ok = (
            dossier.get("home_bias_check") or {}
        ).get("sample_ok", False)
        if (
            dossier.get("match_id")
            and original is not None
            and original.result is not None
            and original.result.used_prior
            and sample_ok
        ):
            warnings.append(
                f"{dossier['match_id']}: prior_knowledge usado con muestra suficiente"
            )

    for dossier, outcome in zip(dossiers, outcomes):
        final = finals_by_match.get(outcome.match_id)
        if final is None:
            continue

        counters[final.ai_status] = counters.get(final.ai_status, 0) + 1
        matches.append(
            _match_summary(
                dossier,
                outcome,
                final,
                originals_by_match.get(outcome.match_id),
            )
        )

        baseline_sign = (dossier.get("baseline") or {}).get("recommended")
        if baseline_sign != final.prediction:
            discrepancies.append(
                {
                    "match_id": outcome.match_id,
                    "baseline": baseline_sign,
                    "final": final.prediction,
                    "confidence": final.confidence,
                }
            )

        if "dudoso" in final.flags:
            dudosos.append(
                {
                    "match_id": outcome.match_id,
                    "prediction": final.prediction,
                    "confidence": final.confidence,
                }
            )

    latencies = [
        outcome.latency_ms for outcome in outcomes if outcome.latency_ms is not None
    ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "jornada": jornada,
        "model": settings.model,
        "base_url": settings.base_url,
        "settings": {
            "concurrency": settings.concurrency,
            "weight": settings.weight,
            "adjustment_limit": settings.adjustment_limit,
            "max_deviation": settings.max_deviation,
            "min_data_quality": settings.min_data_quality,
            "debate_rounds": settings.debate_rounds,
            "seed": settings.seed,
        },
        "matches_total": len(finals),
        "applied": counters["applied"],
        "skipped": counters["skipped"],
        "failed": counters["failed"],
        "discrepancies": discrepancies,
        "dudosos": dudosos,
        "warnings": warnings,
        "timings": {
            "elapsed_seconds": elapsed_seconds,
            "mean_latency_ms": (
                sum(latencies) / len(latencies) if latencies else 0.0
            ),
        },
        "matches": matches,
    }


def _write_json(path: Path, payload) -> None:
    temp_path = path.with_name(f"{path.name}.tmp")
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temp_path, path)


def write_outputs(
    records,
    report,
    app_api_dir,
    processed_dir,
) -> tuple[Path, Path, Path]:
    """Escribe las salidas IA sin tocar nunca ``predictions.json``."""
    app_api_dir = Path(app_api_dir)
    processed_dir = Path(processed_dir)
    app_api_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    predictions_path = app_api_dir / "predictions_ai.json"
    upcoming_path = processed_dir / "upcoming_match_predictions_ai.json"
    report_path = processed_dir / "ai_jornada_report.json"

    _write_json(predictions_path, records)
    _write_json(upcoming_path, records)
    _write_json(report_path, report)

    return predictions_path, upcoming_path, report_path
