"""Señales de equipo y calidad de datos para los dossiers de la capa IA."""
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from typing import Iterable

from src.analysis.factors.importance import calculate_match_context
from src.utils.normalizers import normalize_team_name


@dataclass
class ContextData:
    """Datos recolectados que alimentan la construcción de dossiers."""

    baseline: list[dict]
    quiniela: list[dict]
    standings: list[dict]
    historical_matches: list[dict]
    news: dict
    global_matches: list[dict]
    odds: dict = field(default_factory=dict)
    league_by_team: dict[str, str] = field(default_factory=dict)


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


def _load_json_file(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _validate_baseline_entries(baseline: list[dict]) -> None:
    """Falla pronto si el baseline está vacío o no viene de ``analyze``."""
    if not baseline:
        raise ValueError(
            "El baseline está vacío; ejecuta python main.py analyze primero"
        )
    for entry in baseline:
        if _as_int(entry.get("quiniela_match_number")) is None:
            raise ValueError(
                "Baseline sin quiniela_match_number; "
                "ejecuta python main.py analyze primero"
            )


def _make_default_loader(data_dir: Path):
    mongo_state = {"checked": False, "db": None}

    def _mongo_db():
        if not mongo_state["checked"]:
            mongo_state["checked"] = True
            try:
                from pymongo import MongoClient

                from src.utils.mongo_loader import MONGO_DB, MONGO_URI

                client = MongoClient(
                    MONGO_URI, serverSelectionTimeoutMS=1500
                )
                client.admin.command("ping")
                mongo_state["db"] = client[MONGO_DB]
            except Exception:
                mongo_state["db"] = None
        return mongo_state["db"]

    def _loader(name: str):
        db = _mongo_db()
        if db is not None:
            try:
                data = list(db[name].find({}, {"_id": 0}))
                if data:
                    return data
            except Exception:
                pass

        for candidate in (
            data_dir / "raw" / f"{name}.json",
            data_dir / f"{name}.json",
        ):
            if candidate.exists():
                return _load_json_file(candidate)
        return []

    return _loader


def load_context_data(
    baseline_path: Path | str,
    data_dir: Path | str,
    loader=None,
) -> ContextData:
    """Carga el baseline de la app y las colecciones de enriquecimiento."""
    baseline_path = Path(baseline_path)
    data_dir = Path(data_dir)

    if not baseline_path.exists():
        raise FileNotFoundError(
            f"No existe el baseline {baseline_path}. "
            "Ejecuta python main.py analyze primero."
        )

    baseline = _load_json_file(baseline_path)
    if isinstance(baseline, dict):
        baseline = baseline.get("matches", [])
    if not isinstance(baseline, list):
        raise ValueError("El baseline debe ser una lista de partidos")

    _validate_baseline_entries(baseline)

    if loader is None:
        loader = _make_default_loader(data_dir)

    quiniela = loader("quiniela_matches") or []
    la_liga_standings = loader("la_liga_standings") or []
    segunda_standings = loader("segunda_standings") or []
    la_liga_matches = loader("la_liga_all_matches") or []
    segunda_matches = loader("segunda_all_matches") or []
    global_matches = loader("global_recent_matches") or []

    raw_news = loader("news_data")
    if isinstance(raw_news, list):
        news = raw_news[0] if raw_news else {}
    elif isinstance(raw_news, dict):
        news = raw_news
    else:
        news = {}

    raw_odds = loader("odds") or {}
    if isinstance(raw_odds, list):
        odds = {
            str(item.get("match_number")): item
            for item in raw_odds
            if isinstance(item, dict) and item.get("match_number") is not None
        }
    elif isinstance(raw_odds, dict):
        odds = raw_odds
    else:
        odds = {}

    league_by_team: dict[str, str] = {}
    for league, rows in (
        ("La Liga", la_liga_standings),
        ("Segunda", segunda_standings),
    ):
        for row in rows:
            name = row.get("team_name") or row.get("team") or ""
            if name:
                league_by_team[normalize_team_name(name)] = league

    return ContextData(
        baseline=baseline,
        quiniela=quiniela,
        standings=la_liga_standings + segunda_standings,
        historical_matches=la_liga_matches + segunda_matches,
        news=news,
        global_matches=global_matches,
        odds=odds,
        league_by_team=league_by_team,
    )


def _as_int(value) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _find_standing(standings: Iterable[dict], team_name: str) -> dict:
    normalized = normalize_team_name(team_name)
    for row in standings:
        if normalize_team_name(row.get("team_name", "")) == normalized:
            return row
    return {}


def _team_info(
    name: str,
    standings: Iterable[dict],
    form: dict,
    venue_form: dict,
    venue_key: str,
) -> dict:
    row = _find_standing(standings, name)
    return {
        "name": name,
        "position": row.get("position"),
        "points": row.get("points"),
        "played": row.get("matches_played"),
        "form_last_5": form["form_last_5"],
        "goals_for_avg_5": form["goals_for_avg_5"],
        "goals_against_avg_5": form["goals_against_avg_5"],
        venue_key: venue_form["form_last_5"],
        "venue_points_per_match": venue_form["points_per_match"],
        "venue_matches_analyzed": venue_form["matches_analyzed"],
    }


def _news_for_teams(news: dict, home_name: str, away_name: str) -> dict:
    """Recorta el feed global a las noticias de los dos equipos del partido."""
    if not isinstance(news, dict):
        return {"player_issues": [], "logistic_issues": []}

    teams = {
        normalize_team_name(home_name),
        normalize_team_name(away_name),
    }
    player_issues = []
    for issue in news.get("player_issues", []):
        team = normalize_team_name(
            issue.get("team") or issue.get("team_name") or ""
        )
        if team in teams:
            player_issues.append(issue)

    return {
        "player_issues": player_issues,
        "logistic_issues": news.get("logistic_issues", []),
    }


def _injuries_from_news(news: dict, home_name: str, away_name: str) -> dict:
    player_issues = news.get("player_issues", []) if isinstance(news, dict) else []
    injuries = {"home": [], "away": []}
    normalized_home = normalize_team_name(home_name)
    normalized_away = normalize_team_name(away_name)

    for issue in player_issues:
        team = normalize_team_name(issue.get("team") or issue.get("team_name") or "")
        entry = {
            "name": issue.get("player") or issue.get("name"),
            "rating": None,
            "confidence": "low",
            "source": issue.get("source"),
        }
        if team and team == normalized_home:
            injuries["home"].append(entry)
        elif team and team == normalized_away:
            injuries["away"].append(entry)

    return injuries


def home_bias_check(
    baseline: dict,
    home_venue_form: dict,
    away_venue_form: dict,
) -> dict:
    """Contrasta la ventaja local del baseline con el split fuera del visitante."""
    probabilities = baseline.get("probabilities", {})
    p1 = float(probabilities.get("1", 0.0))
    px = float(probabilities.get("X", 0.0))
    p2 = float(probabilities.get("2", 0.0))

    home_ppp = float(home_venue_form.get("points_per_match", 0.0))
    away_ppp = float(away_venue_form.get("points_per_match", 0.0))
    home_sample = int(home_venue_form.get("matches_analyzed", 0))
    away_sample = int(away_venue_form.get("matches_analyzed", 0))

    home_favored = (
        (p1 + px + p2) > 0 and p1 >= px and p1 >= p2
    )
    gap = p1 - max(px, p2)
    has_venue_data = home_sample > 0 and away_sample > 0
    away_resistant = has_venue_data and away_ppp >= home_ppp

    if home_favored and away_resistant and gap <= 10:
        risk = "high"
    elif home_favored and away_resistant:
        risk = "medium"
    else:
        risk = "low"

    sample_ok = min(home_sample, away_sample) >= 5
    if (p1 + px + p2) <= 0:
        reason = "Sin probabilidades de baseline; no se puede evaluar el sesgo local."
    elif not has_venue_data:
        reason = (
            "Sin muestra de venue para ambos equipos; "
            "no se puede evaluar el rendimiento fuera."
        )
    else:
        reason = (
            f"Baseline {'favorece' if home_favored else 'no favorece'} al local "
            f"(gap {gap:.1f}); local {home_ppp:.2f} PPG en casa vs visitante "
            f"{away_ppp:.2f} PPG fuera; muestra {home_sample}/{away_sample}."
        )

    return {
        "baseline_home_favored": home_favored,
        "baseline_home_gap": round(gap, 2),
        "home_ppp": round(home_ppp, 2),
        "away_ppp": round(away_ppp, 2),
        "venue_edge": round(home_ppp - away_ppp, 2),
        "home_sample": home_sample,
        "away_sample": away_sample,
        "sample_ok": sample_ok,
        "risk": risk,
        "reason": reason,
    }


def build_dossiers(data: ContextData, settings) -> list[dict]:
    """Construye un dossier por partido del baseline, en orden de Quiniela."""
    by_number: dict[int, dict] = {}
    for q_match in data.quiniela:
        number = _as_int(q_match.get("numero"))
        if number is None:
            continue
        if number in by_number:
            raise ValueError(f"Partido duplicado en la quiniela: {number}")
        by_number[number] = q_match

    seen_numbers: set[int] = set()
    ordered_entries = []
    for entry in data.baseline:
        number = _as_int(entry.get("quiniela_match_number"))
        if number is None:
            raise ValueError(
                "Baseline sin quiniela_match_number; "
                "ejecuta python main.py analyze primero"
            )
        if number in seen_numbers:
            raise ValueError(f"Partido duplicado en el baseline: {number}")
        seen_numbers.add(number)
        ordered_entries.append((number, entry))

    ordered_entries.sort(key=lambda item: item[0])

    dossiers = []
    for number, entry in ordered_entries:
        q_match = by_number.get(number)
        if q_match is None:
            raise ValueError(f"No hay partido de quiniela para el número {number}")

        home_name = (
            q_match.get("equipo_local_normalizado")
            or q_match.get("equipo_local")
            or entry["match_info"]["home_team"]
        )
        away_name = (
            q_match.get("equipo_visitante_normalizado")
            or q_match.get("equipo_visitante")
            or entry["match_info"]["away_team"]
        )

        baseline_home = (entry.get("match_info") or {}).get("home_team", "")
        baseline_away = (entry.get("match_info") or {}).get("away_team", "")
        if (
            normalize_team_name(baseline_home) != normalize_team_name(home_name)
            or normalize_team_name(baseline_away)
            != normalize_team_name(away_name)
        ):
            raise ValueError(
                f"El baseline del partido {number} no coincide con la quiniela "
                f"({baseline_home} vs {baseline_away} != "
                f"{home_name} vs {away_name}); "
                "ejecuta python main.py analyze primero"
            )

        match_date = _parse_date(entry["match_info"]["date"])

        form_home = summarize_form(
            home_name, data.historical_matches, as_of=match_date
        )
        form_away = summarize_form(
            away_name, data.historical_matches, as_of=match_date
        )
        home_venue_form = summarize_form(
            home_name,
            data.historical_matches,
            as_of=match_date,
            venue_filter="home",
        )
        away_venue_form = summarize_form(
            away_name,
            data.historical_matches,
            as_of=match_date,
            venue_filter="away",
        )
        h2h = summarize_h2h(
            home_name,
            away_name,
            data.historical_matches,
            as_of=match_date,
        )
        rest_home = rest_days(home_name, match_date, data.historical_matches)
        rest_away = rest_days(away_name, match_date, data.historical_matches)
        importance = calculate_match_context(
            home_name, away_name, data.standings
        )

        injuries = _injuries_from_news(data.news, home_name, away_name)
        has_injuries = bool(injuries["home"] or injuries["away"])

        odds_for_match = (
            data.odds.get(str(number)) or data.odds.get(number) or {}
        )
        if isinstance(odds_for_match, dict) and "odds" in odds_for_match:
            odds_for_match = odds_for_match["odds"]

        factors = entry.get("factors", {}) or {}
        losilla = entry.get("losilla_data") or factors.get("losilla_data")
        has_losilla = bool(losilla)

        has_odds = bool(odds_for_match) or bool(factors.get("odds_used"))
        has_xg = bool(factors.get("xg_used"))

        quality = data_quality(
            has_odds=has_odds,
            has_losilla=has_losilla,
            has_injuries=has_injuries,
            has_xg=has_xg,
            matches_home=form_home["matches_analyzed"],
            matches_away=form_away["matches_analyzed"],
        )

        probabilities = entry.get("probabilities", {})
        baseline = {
            "probabilities": {
                "1": probabilities.get("home", 0.0),
                "X": probabilities.get("draw", 0.0),
                "2": probabilities.get("away", 0.0),
            },
            "recommended": entry.get("prediction"),
            "confidence": entry.get("confidence"),
            "factors": factors,
            "predicted_score": entry.get("predicted_score")
            or factors.get("predicted_score"),
        }

        dossiers.append(
            {
                "match_id": f"q{number}",
                "quiniela_number": number,
                "league": data.league_by_team.get(
                    normalize_team_name(home_name), "Unknown"
                ),
                "match_date": match_date.isoformat(),
                "home_team": _team_info(
                    home_name,
                    data.standings,
                    form_home,
                    home_venue_form,
                    "home_form_last_5",
                ),
                "away_team": _team_info(
                    away_name,
                    data.standings,
                    form_away,
                    away_venue_form,
                    "away_form_last_5",
                ),
                "h2h": h2h,
                "rest_days": {"home": rest_home, "away": rest_away},
                "importance": importance,
                "injuries": injuries,
                "news": _news_for_teams(data.news, home_name, away_name),
                "odds": odds_for_match,
                "losilla": losilla,
                "baseline": baseline,
                "home_bias_check": home_bias_check(
                    baseline, home_venue_form, away_venue_form
                ),
                "data_quality": quality,
            }
        )

    return dossiers
