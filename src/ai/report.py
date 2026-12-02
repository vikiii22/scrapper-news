"""Informe de la jornada y escritura de las salidas de la capa IA."""
from datetime import datetime, timezone
import json
from pathlib import Path


def build_match_record(dossier: dict, outcome, final) -> dict:
    """Combina el dossier, el análisis y la predicción final de un partido."""
    result = outcome.result
    debate = None
    if result is not None and (result.revised or outcome.sign_changed):
        debate = {
            "revised": result.revised,
            "sign_changed": outcome.sign_changed,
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
        "ai_analysis": result.model_dump(by_alias=True) if result else None,
        "debate": debate,
        "error": outcome.error,
        "final_probabilities": final.probabilities,
        "final_prediction": final.prediction,
        "final_confidence": final.confidence,
        "data_quality": dossier.get("data_quality"),
        "flags": final.flags,
        "ai_status": final.ai_status,
    }


def _match_summary(dossier: dict, outcome, final) -> dict:
    baseline = dossier.get("baseline") or {}
    return {
        "match_id": outcome.match_id,
        "quiniela_number": dossier.get("quiniela_number"),
        "home_team": dossier["home_team"]["name"],
        "away_team": dossier["away_team"]["name"],
        "baseline_prediction": baseline.get("recommended"),
        "final_prediction": final.prediction,
        "final_confidence": final.confidence,
        "ai_status": final.ai_status,
        "flags": final.flags,
        "data_quality": (dossier.get("data_quality") or {}).get("score"),
        "error": outcome.error,
    }


def build_report(
    jornada,
    settings,
    outcomes,
    finals,
    dossiers,
    elapsed_seconds: float = 0.0,
) -> dict:
    """Construye el informe de la jornada con contadores y discrepancias."""
    finals_by_match = {final.match_id: final for final in finals}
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

    for dossier, outcome in zip(dossiers, outcomes):
        final = finals_by_match.get(outcome.match_id)
        if final is None:
            continue

        counters[final.ai_status] = counters.get(final.ai_status, 0) + 1
        matches.append(_match_summary(dossier, outcome, final))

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
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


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
