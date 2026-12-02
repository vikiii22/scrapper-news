"""Señales de equipo y calidad de datos para los dossiers de la capa IA."""
from datetime import datetime
from typing import Iterable

from src.utils.normalizers import normalize_team_name


def _parse_date(value) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _team_is_home(match: dict, normalized_team: str) -> bool | None:
    home = normalize_team_name(match.get("home_team_name", ""))
    away = normalize_team_name(match.get("away_team_name", ""))
    if home == normalized_team:
        return True
    if away == normalized_team:
        return False
    return None


def _has_score(match: dict) -> bool:
    return match.get("home_score") is not None and match.get("away_score") is not None


def summarize_form(
    team_name: str,
    matches: Iterable[dict],
    last_n: int = 5,
    as_of: datetime | str | None = None,
    venue_filter: str | None = None,
) -> dict:
    """Resume la forma reciente de un equipo desde su propia perspectiva."""
    normalized_team = normalize_team_name(team_name)
    cutoff = _parse_date(as_of) if as_of is not None else None

    recent: list[tuple[datetime, dict, bool]] = []
    for match in matches:
        if not _has_score(match):
            continue
        is_home = _team_is_home(match, normalized_team)
        if is_home is None:
            continue
        if venue_filter == "home" and not is_home:
            continue
        if venue_filter == "away" and is_home:
            continue
        match_date = _parse_date(match["date"])
        if cutoff is not None and match_date >= cutoff:
            continue
        recent.append((match_date, match, is_home))

    recent.sort(key=lambda item: item[0], reverse=True)
    recent = recent[:last_n]

    form: list[str] = []
    goals_for = 0
    goals_against = 0
    points = 0
    for _, match, is_home in recent:
        scored = match["home_score"] if is_home else match["away_score"]
        conceded = match["away_score"] if is_home else match["home_score"]
        goals_for += scored
        goals_against += conceded
        if scored > conceded:
            form.append("W")
            points += 3
        elif scored == conceded:
            form.append("D")
            points += 1
        else:
            form.append("L")

    analyzed = len(recent)
    return {
        "matches_analyzed": analyzed,
        "form_last_5": form,
        "goals_for_avg_5": goals_for / analyzed if analyzed else 0.0,
        "goals_against_avg_5": goals_against / analyzed if analyzed else 0.0,
        "points_per_match": points / analyzed if analyzed else 0.0,
    }


def summarize_h2h(
    home_team: str,
    away_team: str,
    matches: Iterable[dict],
    last_n: int = 5,
    as_of: datetime | str | None = None,
) -> dict:
    """Resume los enfrentamientos directos desde la perspectiva del local actual."""
    normalized_home = normalize_team_name(home_team)
    normalized_away = normalize_team_name(away_team)
    cutoff = _parse_date(as_of) if as_of is not None else None

    recent: list[tuple[datetime, dict]] = []
    for match in matches:
        if not _has_score(match):
            continue
        match_home = normalize_team_name(match.get("home_team_name", ""))
        match_away = normalize_team_name(match.get("away_team_name", ""))
        if {match_home, match_away} != {normalized_home, normalized_away}:
            continue
        match_date = _parse_date(match["date"])
        if cutoff is not None and match_date >= cutoff:
            continue
        recent.append((match_date, match))

    recent.sort(key=lambda item: item[0], reverse=True)
    recent = recent[:last_n]

    last_5: list[str] = []
    home_wins = draws = away_wins = 0
    for _, match in recent:
        match_home = normalize_team_name(match.get("home_team_name", ""))
        home_score = match["home_score"]
        away_score = match["away_score"]

        if match_home == normalized_home:
            sign = "1" if home_score > away_score else "X" if home_score == away_score else "2"
        else:
            sign = "2" if home_score > away_score else "X" if home_score == away_score else "1"

        last_5.append(sign)
        if sign == "1":
            home_wins += 1
        elif sign == "X":
            draws += 1
        else:
            away_wins += 1

    return {
        "last_5": last_5,
        "home_wins": home_wins,
        "draws": draws,
        "away_wins": away_wins,
    }


def rest_days(
    team_name: str,
    match_date: datetime | str,
    matches: Iterable[dict],
) -> int | None:
    """Días desde el partido anterior del equipo, o ``None`` si no hay histórico."""
    normalized_team = normalize_team_name(team_name)
    target = _parse_date(match_date)

    previous_dates = []
    for match in matches:
        if not _has_score(match):
            continue
        if _team_is_home(match, normalized_team) is None:
            continue
        match_date_value = _parse_date(match["date"])
        if match_date_value < target:
            previous_dates.append(match_date_value)

    if not previous_dates:
        return None
    return (target.date() - max(previous_dates).date()).days


def data_quality(
    has_odds: bool,
    has_losilla: bool,
    has_injuries: bool,
    has_xg: bool,
    matches_home: int,
    matches_away: int,
) -> dict:
    """Calcula la cobertura de señales y devuelve avisos legibles."""
    score = 0.0
    if has_odds:
        score += 0.15
    if has_losilla:
        score += 0.15
    if has_injuries:
        score += 0.10
    if has_xg:
        score += 0.10
    score += 0.25 * min(matches_home, 5) / 5
    score += 0.25 * min(matches_away, 5) / 5

    warnings = []
    if not has_odds:
        warnings.append("Sin cuotas")
    if not has_losilla:
        warnings.append("Sin datos de Losilla")
    if not has_injuries:
        warnings.append("Sin bajas/noticias fiables")
    if not has_xg:
        warnings.append("Sin xG")
    if matches_home < 5:
        warnings.append(f"Solo {matches_home} partidos del local")
    if matches_away < 5:
        warnings.append(f"Solo {matches_away} partidos del visitante")

    return {
        "score": score,
        "has_odds": has_odds,
        "has_losilla": has_losilla,
        "has_injuries": has_injuries,
        "has_xg": has_xg,
        "matches_home": matches_home,
        "matches_away": matches_away,
        "warnings": warnings,
    }
