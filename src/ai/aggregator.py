"""Agregación determinista del baseline y los ajustes propuestos por la IA."""
import math

from .schemas import AnalysisOutcome, FinalPrediction


SIGNS = ("1", "X", "2")


def _clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def _center(values: dict[str, float]) -> dict[str, float]:
    mean = sum(values.values()) / len(values)
    return {sign: value - mean for sign, value in values.items()}


def _project(values: dict[str, float], limit: float) -> dict[str, float]:
    """Acota y centra un vector para que ``|v_i| <= limit`` y ``sum(v)=0``."""
    projected = {sign: _clamp(value, limit) for sign, value in values.items()}
    projected = _center(projected)
    peak = max(abs(value) for value in projected.values())
    if peak > limit:
        projected = {sign: value * (limit / peak) for sign, value in projected.items()}
    return projected


def _normalize(values: dict[str, float]) -> dict[str, float]:
    total = sum(values.values())
    if total <= 0:
        return {sign: 100.0 / len(values) for sign in values}
    return {sign: value * 100.0 / total for sign, value in values.items()}


def _floor_and_renormalize(
    values: dict[str, float], floor: float = 1.0
) -> dict[str, float]:
    return _normalize({sign: max(value, floor) for sign, value in values.items()})


def _argmax(probabilities: dict[str, float]) -> str:
    return max(SIGNS, key=lambda sign: probabilities[sign])


def _fallback(
    match_id: str, probabilities: dict[str, float], status: str
) -> FinalPrediction:
    return FinalPrediction(
        match_id=match_id,
        probabilities=dict(probabilities),
        prediction=_argmax(probabilities),
        confidence=max(probabilities.values()),
        ai_status=status,
        adjustment_applied={sign: 0.0 for sign in SIGNS},
        flags=[],
    )


def _baseline_probabilities(baseline: dict) -> dict[str, float]:
    raw = baseline.get("probabilities")
    if not isinstance(raw, dict):
        raise ValueError("El baseline no tiene probabilidades válidas")
    try:
        probabilities = {sign: float(raw[sign]) for sign in SIGNS}
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "El baseline debe tener probabilidades '1', 'X' y '2'"
        ) from exc

    if any(
        not math.isfinite(value) or value < 0
        for value in probabilities.values()
    ):
        raise ValueError("Las probabilidades del baseline deben ser finitas y >= 0")

    total = sum(probabilities.values())
    if abs(total - 100.0) > 0.01:
        raise ValueError(
            f"Las probabilidades del baseline deben sumar 100 (suman {total:.2f})"
        )
    return probabilities


def aggregate(
    baseline: dict,
    outcome: AnalysisOutcome,
    quality: dict,
    settings,
) -> FinalPrediction:
    """Combina baseline y análisis con las cotas y precedencia del diseño."""
    probabilities = _baseline_probabilities(baseline)

    if outcome.result is None:
        return _fallback(outcome.match_id, probabilities, "failed")

    score = float(quality["score"])
    if score < settings.min_data_quality:
        return _fallback(outcome.match_id, probabilities, "skipped")

    raw_adjustments = outcome.result.adjustments.model_dump(by_alias=True)
    adjustment = _project(
        {sign: float(raw_adjustments[sign]) for sign in SIGNS},
        settings.adjustment_limit,
    )

    weight = settings.weight * score
    if outcome.sign_changed:
        weight *= 0.6

    delta = _project(
        {sign: weight * adjustment[sign] for sign in SIGNS},
        settings.max_deviation,
    )

    final_probabilities = probabilities
    for attempt in range(4):
        final_probabilities = _floor_and_renormalize(
            _normalize({sign: probabilities[sign] + delta[sign] for sign in SIGNS})
        )
        deviation = max(
            abs(final_probabilities[sign] - probabilities[sign]) for sign in SIGNS
        )
        if deviation <= settings.max_deviation + 0.01:
            break
        if attempt < 3:
            delta = {sign: value * 0.99 for sign, value in delta.items()}

    maximum = max(final_probabilities.values())
    flags = ["dudoso"] if maximum < 45 else []

    return FinalPrediction(
        match_id=outcome.match_id,
        probabilities=final_probabilities,
        prediction=_argmax(final_probabilities),
        confidence=maximum,
        ai_status="applied",
        adjustment_applied=delta,
        flags=flags,
    )
