"""Métricas y validación walk-forward de la capa IA.

El histórico local es corto: este módulo es un indicador, no una prueba
estadística. La validación principal es el shadow mode de la jornada real.
"""
from dataclasses import dataclass
from datetime import datetime
import math

from src.analysis.predictor import PredictionEngine
from src.models.match import MatchStatus, match_from_raw


SIGNS = ("1", "X", "2")


@dataclass
class BacktestMetrics:
    """Métricas agregadas de una muestra de predicciones."""

    n: int
    accuracy: float
    log_loss: float
    brier: float


def _parse_date(value) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _has_score(match: dict) -> bool:
    return match.get("home_score") is not None and match.get("away_score") is not None


def _normalized(probabilities: dict) -> dict[str, float]:
    total = sum(float(probabilities[sign]) for sign in SIGNS)
    if total <= 0:
        return {sign: 1.0 / len(SIGNS) for sign in SIGNS}
    return {sign: float(probabilities[sign]) / total for sign in SIGNS}


def compute_metrics(probabilities, results) -> BacktestMetrics:
    """Calcula accuracy 1X2, log-loss y Brier multiclase."""
    if len(probabilities) != len(results):
        raise ValueError(
            "probabilities y results deben tener la misma longitud"
        )
    n = len(results)
    if n == 0:
        return BacktestMetrics(n=0, accuracy=0.0, log_loss=0.0, brier=0.0)

    correct = 0
    log_loss = 0.0
    brier = 0.0
    for probability, result in zip(probabilities, results):
        normalized = _normalized(probability)
        predicted = max(SIGNS, key=lambda sign: normalized[sign])
        if predicted == result:
            correct += 1

        log_loss -= math.log(max(normalized[result], 1e-15))
        brier += sum(
            (normalized[sign] - (1.0 if sign == result else 0.0)) ** 2
            for sign in SIGNS
        )

    return BacktestMetrics(
        n=n,
        accuracy=correct / n,
        log_loss=log_loss / n,
        brier=brier / n,
    )


def build_standings_as_of(matches, as_of) -> list[dict]:
    """Reconstruye la clasificación con los partidos anteriores a ``as_of``."""
    cutoff = _parse_date(as_of)
    table: dict[str, dict] = {}

    for match in matches:
        if not _has_score(match):
            continue
        try:
            match_date = _parse_date(match["date"])
        except (KeyError, TypeError, ValueError):
            continue
        if match_date >= cutoff:
            continue

        home = match["home_team_name"]
        away = match["away_team_name"]
        home_score = match["home_score"]
        away_score = match["away_score"]

        for team, scored, conceded in (
            (home, home_score, away_score),
            (away, away_score, home_score),
        ):
            row = table.setdefault(
                team,
                {
                    "team_name": team,
                    "points": 0,
                    "matches_played": 0,
                    "wins": 0,
                    "draws": 0,
                    "losses": 0,
                    "goals_for": 0,
                    "goals_against": 0,
                },
            )
            row["matches_played"] += 1
            row["goals_for"] += scored
            row["goals_against"] += conceded
            if scored > conceded:
                row["wins"] += 1
                row["points"] += 3
            elif scored == conceded:
                row["draws"] += 1
                row["points"] += 1
            else:
                row["losses"] += 1

    rows = []
    for row in table.values():
        row["goal_difference"] = row["goals_for"] - row["goals_against"]
        rows.append(row)

    rows.sort(
        key=lambda row: (
            -row["points"],
            -row["goal_difference"],
            -row["goals_for"],
            row["team_name"],
        )
    )
    for position, row in enumerate(rows, start=1):
        row["position"] = position
    return rows


def walk_forward_baseline(matches, min_history: int = 20) -> list[dict]:
    """Predice cada partido usando solo los anteriores a su fecha."""
    ordered = sorted(matches, key=lambda match: _parse_date(match["date"]))
    rows = []

    for index, target in enumerate(ordered):
        try:
            target_date = _parse_date(target["date"])
        except (KeyError, TypeError, ValueError):
            continue

        previous_raw = [
            match
            for match in ordered[:index]
            if _has_score(match)
            and _parse_date(match["date"]) < target_date
        ]
        if len(previous_raw) < min_history:
            continue

        try:
            historical_matches = [
                match_from_raw(raw, status=MatchStatus.FINISHED)
                for raw in previous_raw
            ]
            target_match = match_from_raw(target, status=MatchStatus.SCHEDULED)
        except (KeyError, TypeError, ValueError):
            continue

        standings = build_standings_as_of(previous_raw, target_date)
        engine = PredictionEngine(
            historical_matches=historical_matches,
            standings=standings,
        )
        prediction = engine.predict(target_match)

        rows.append(
            {
                "date": target_date.isoformat(),
                "home": target_match.home_team.name,
                "away": target_match.away_team.name,
                "probs": {
                    "1": prediction.prob_home,
                    "X": prediction.prob_draw,
                    "2": prediction.prob_away,
                },
                "result": target_match.result,
            }
        )

    return rows
