"""Ejecución concurrente de los analistas de partido."""
from concurrent.futures import ThreadPoolExecutor
import time

from .client import LLMConnectionError
from .prompts import build_analysis_messages
from .schemas import AnalysisOutcome, AnalysisResult


def _analyze_one(dossier: dict, client) -> AnalysisOutcome:
    match_id = dossier["match_id"]
    start = time.perf_counter()
    try:
        messages = build_analysis_messages(dossier)
        payload = client.chat_json(messages[0]["content"], messages[1]["content"])
        result = AnalysisResult.model_validate(payload)
        if result.match_id != match_id:
            raise ValueError(
                f"match_id mismatch: {result.match_id} != {match_id}"
            )
        latency_ms = int((time.perf_counter() - start) * 1000)
        return AnalysisOutcome(
            match_id=match_id, result=result, latency_ms=latency_ms
        )
    except LLMConnectionError:
        raise
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        return AnalysisOutcome(
            match_id=match_id,
            result=None,
            error=f"invalid analysis result: {exc}",
            latency_ms=latency_ms,
        )


def run_analyses(dossiers: list[dict], client, settings) -> list[AnalysisOutcome]:
    """Ejecuta un analista por dossier, con concurrencia acotada y orden estable."""
    with ThreadPoolExecutor(max_workers=settings.concurrency) as executor:
        return list(
            executor.map(lambda dossier: _analyze_one(dossier, client), dossiers)
        )
