"""Pipeline de la capa IA: contexto, analistas, contraste y agregación."""
import argparse
from dataclasses import replace
from pathlib import Path
import time

from src.config.settings import DATA_DIR

from .aggregator import aggregate
from .analyst import run_analyses
from .client import LLMClient, LLMError
from .context import build_dossiers, load_context_data
from .debate import run_debate
from .report import build_match_record, build_report, write_outputs
from .settings import AISettings


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def run_pipeline(
    baseline_path,
    app_api_dir,
    processed_dir,
    settings,
    client=None,
    limit: int | None = None,
    dry_run: bool = False,
    data_dir=None,
    jornada=None,
) -> dict:
    """Ejecuta la capa IA completa o solo construye los dossiers en dry-run."""
    if limit is not None and limit < 1:
        raise ValueError("--limit debe ser >= 1")
    if not dry_run:
        if not settings.enabled:
            raise ValueError("La capa IA está desactivada (AI_ENABLED=false)")
        if not settings.model.strip():
            raise ValueError(
                "Falta LLM_MODEL; configura el modelo de Ollama antes de ejecutar"
            )

    data = load_context_data(
        Path(baseline_path), Path(data_dir) if data_dir is not None else DATA_DIR
    )
    if jornada is None:
        for q_match in getattr(data, "quiniela", []) or []:
            value = q_match.get("jornada")
            if value is not None:
                jornada = value
                break

    dossiers = build_dossiers(data, settings)
    if limit is not None:
        dossiers = dossiers[:limit]
    if not dossiers:
        raise ValueError(
            "No hay partidos en el baseline; ejecuta python main.py analyze primero"
        )

    if dry_run:
        return {"dry_run": True, "dossiers": dossiers}

    if client is None:
        client = LLMClient(settings)

    started = time.perf_counter()
    outcomes = run_analyses(dossiers, client, settings)
    revised_outcomes = run_debate(dossiers, outcomes, client, settings)
    finals = [
        aggregate(dossier["baseline"], outcome, dossier["data_quality"], settings)
        for dossier, outcome in zip(dossiers, revised_outcomes)
    ]
    records = [
        build_match_record(dossier, outcome, final, original)
        for dossier, original, outcome, final in zip(
            dossiers, outcomes, revised_outcomes, finals
        )
    ]
    elapsed_seconds = time.perf_counter() - started
    report = build_report(
        jornada,
        settings,
        revised_outcomes,
        finals,
        dossiers,
        elapsed_seconds=elapsed_seconds,
        original_outcomes=outcomes,
    )
    write_outputs(records, report, app_api_dir, processed_dir)

    return {
        "dry_run": False,
        "dossiers": dossiers,
        "outcomes": outcomes,
        "revised_outcomes": revised_outcomes,
        "finals": finals,
        "records": records,
        "report": report,
    }


def format_match_result(record: dict, position: int) -> str:
    """Formatea el 1X2 final y el razonamiento aplicado de un partido."""
    match_info = record.get("match_info") or {}
    home = match_info.get("home_team", "?")
    away = match_info.get("away_team", "?")
    status = record.get("ai_status")

    if status != "applied" or not record.get("final_prediction"):
        error = record.get("error") or "sin análisis"
        return (
            f"{position}. {home} vs {away} - sin resultado ({status})\n"
            f"   Error: {error}"
        )

    debate = record.get("debate") or {}
    analysis = (
        debate.get("revised_analysis")
        or record.get("ai_analysis")
        or {}
    )
    reasoning = analysis.get("reasoning") or "Sin razonamiento disponible."

    return (
        f"{position}. {home} vs {away} - 1X2: {record['final_prediction']}\n"
        f"   Razonamiento: {reasoning}"
    )


def main(argv=None) -> int:
    """CLI ``analyze-ai``."""
    parser = argparse.ArgumentParser(
        prog="analyze-ai",
        description="Analiza la jornada con la capa IA local.",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=PROJECT_ROOT / "app" / "api" / "predictions.json",
    )
    parser.add_argument(
        "--app-api-dir", type=Path, default=PROJECT_ROOT / "app" / "api"
    )
    parser.add_argument(
        "--processed-dir", type=Path, default=PROJECT_ROOT / "data" / "processed"
    )
    parser.add_argument("--jornada", type=int, default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--no-debate", action="store_true")
    parser.add_argument("--concurrency", type=int, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    overrides = {}
    if args.model:
        overrides["model"] = args.model
    if args.no_debate:
        overrides["debate_rounds"] = 0
    if args.concurrency is not None:
        overrides["concurrency"] = args.concurrency

    try:
        try:
            from dotenv import load_dotenv
        except ImportError:
            pass
        else:
            load_dotenv()

        settings = AISettings.from_env()
        if overrides:
            settings = replace(settings, **overrides)
        settings._validate()
        result = run_pipeline(
            args.baseline,
            args.app_api_dir,
            args.processed_dir,
            settings,
            limit=args.limit,
            dry_run=args.dry_run,
            jornada=args.jornada,
        )
    except (ValueError, FileNotFoundError, LLMError) as exc:
        print(f"Error: {exc}")
        return 1

    if result["dry_run"]:
        print(
            f"Dry run: {len(result['dossiers'])} dossiers construidos "
            "sin llamar al modelo."
        )
        return 0

    report = result["report"]
    print(
        f"Jornada {report['jornada']}: {report['matches_total']} partidos "
        f"({report['applied']} aplicados, {report['skipped']} omitidos, "
        f"{report['failed']} fallidos)."
    )
    print("\nResultados:")
    for position, record in enumerate(result["records"], start=1):
        print(format_match_result(record, position))

    print(
        f"\nSalidas: {args.app_api_dir / 'predictions_ai.json'}, "
        f"{args.processed_dir / 'upcoming_match_predictions_ai.json'}, "
        f"{args.processed_dir / 'ai_jornada_report.json'}"
    )
    return 0
