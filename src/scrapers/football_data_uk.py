"""Históricos actuales de La Liga y Segunda desde football-data.co.uk.

La fuente publica un CSV por división y temporada con resultados, xG y cuotas.
Se usa para refrescar los partidos históricos y reconstruir la clasificación
actual sin depender de Sofascore.
"""
import csv
from datetime import datetime
import io
import json
from pathlib import Path

import httpx

from src.utils.normalizers import normalize_team_name


BASE_URL = "https://www.football-data.co.uk/mmz4281/{season}/{division}.csv"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}
DIVISIONS = (
    ("SP1", "La Liga", "la_liga"),
    ("SP2", "Segunda", "segunda"),
)

FOOTBALL_DATA_ALIASES = {
    # La Liga
    "Alaves": "Deportivo Alavés",
    "Ath Bilbao": "Athletic Club",
    "Ath Madrid": "Atlético Madrid",
    "Barcelona": "Barcelona",
    "Betis": "Real Betis",
    "Celta": "Celta Vigo",
    "Elche": "Elche",
    "Espanol": "Espanyol",
    "Getafe": "Getafe",
    "La Coruna": "Deportivo La Coruña",
    "Levante": "Levante",
    "Malaga": "Málaga",
    "Osasuna": "Osasuna",
    "Real Madrid": "Real Madrid",
    "Santander": "Real Racing Club",
    "Sevilla": "Sevilla",
    "Sociedad": "Real Sociedad",
    "Valencia": "Valencia",
    "Vallecano": "Rayo Vallecano",
    "Villarreal": "Villarreal",
    # Segunda
    "Albacete": "Albacete Balompié",
    "Almeria": "Almería",
    "Andorra": "FC Andorra",
    "Burgos": "Burgos Club de Fútbol",
    "Cadiz": "Cádiz",
    "Castellon": "CD Castellón",
    "Celta B": "Celta Vigo B",
    "Ceuta": "AD Ceuta",
    "Cordoba": "Córdoba",
    "Eibar": "Eibar",
    "Eldense": "CD Eldense",
    "Girona": "Girona FC",
    "Granada": "Granada",
    "Las Palmas": "Las Palmas",
    "Leganes": "Leganés",
    "Mallorca": "Mallorca",
    "Oviedo": "Real Oviedo",
    "Sabadell": "Sabadell",
    "Sociedad B": "Real Sociedad B U21",
    "Sp Gijon": "Sporting Gijón",
    "Tenerife": "Tenerife",
    "Valladolid": "Real Valladolid",
}


def current_season_code(now: datetime | None = None) -> str:
    """Código de temporada de football-data.co.uk (ej. 2026-27 -> 2627)."""
    now = now or datetime.now()
    start = now.year if now.month >= 7 else now.year - 1
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def _get_csv(url: str) -> str:
    response = httpx.get(
        url,
        headers=HEADERS,
        timeout=30.0,
        follow_redirects=True,
    )
    response.raise_for_status()
    response.encoding = "utf-8"
    return response.text.lstrip("\ufeff")


def _canonical_team(name: str) -> str:
    return FOOTBALL_DATA_ALIASES.get(name, normalize_team_name(name))


def _parse_kickoff(date_value: str, time_value: str) -> str:
    time_value = (time_value or "").strip() or "00:00"
    parsed = datetime.strptime(
        f"{date_value.strip()} {time_value}", "%d/%m/%Y %H:%M"
    )
    return parsed.isoformat()


def _parse_matches(text: str, league: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    raw_matches = []

    for row in reader:
        home = (row.get("HomeTeam") or "").strip()
        away = (row.get("AwayTeam") or "").strip()
        home_goals = (row.get("FTHG") or "").strip()
        away_goals = (row.get("FTAG") or "").strip()
        if not home or not away or not home_goals or not away_goals:
            continue
        try:
            kickoff = _parse_kickoff(row.get("Date", ""), row.get("Time", ""))
        except (TypeError, ValueError):
            continue
        raw_matches.append(
            {
                "home": _canonical_team(home),
                "away": _canonical_team(away),
                "home_score": int(home_goals),
                "away_score": int(away_goals),
                "date": kickoff,
                "league": league,
            }
        )

    teams = sorted(
        {m["home"] for m in raw_matches} | {m["away"] for m in raw_matches}
    )
    team_ids = {team: 5000 + index for index, team in enumerate(teams)}

    matches = []
    for index, raw in enumerate(raw_matches, start=1):
        matches.append(
            {
                "id": index,
                "home_team_name": raw["home"],
                "home_team_id": team_ids[raw["home"]],
                "away_team_name": raw["away"],
                "away_team_id": team_ids[raw["away"]],
                "home_score": raw["home_score"],
                "away_score": raw["away_score"],
                "date": raw["date"],
                "league": raw["league"],
                "status": "FT",
            }
        )
    return matches


def build_standings(matches: list[dict]) -> list[dict]:
    """Reconstruye la clasificación a partir de los partidos jugados."""
    table = {}

    for match in matches:
        home = match["home_team_name"]
        away = match["away_team_name"]
        home_goals = match["home_score"]
        away_goals = match["away_score"]

        for team, scored, conceded in (
            (home, home_goals, away_goals),
            (away, away_goals, home_goals),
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


def _write_json(path: Path, payload) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def refresh_historical_data(
    data_dir=None,
    season_code: str | None = None,
    fetch=None,
) -> dict:
    """Descarga la temporada actual y actualiza históricos y clasificaciones."""
    from src.config.settings import RAW_DATA_DIR

    data_dir = Path(data_dir) if data_dir is not None else RAW_DATA_DIR
    season_code = season_code or current_season_code()
    fetch = fetch or _get_csv

    parsed = {}
    for division, league, key in DIVISIONS:
        csv_text = fetch(BASE_URL.format(season=season_code, division=division))
        matches = _parse_matches(csv_text, league)
        if not matches:
            raise ValueError(
                f"Sin partidos para {league} en la temporada {season_code}"
            )
        parsed[key] = matches

    standings = {
        key: build_standings(parsed[key])
        for key in parsed
    }

    _write_json(data_dir / "la_liga_all_matches.json", parsed["la_liga"])
    _write_json(data_dir / "segunda_all_matches.json", parsed["segunda"])
    _write_json(data_dir / "la_liga_standings.json", standings["la_liga"])
    _write_json(data_dir / "segunda_standings.json", standings["segunda"])

    return {
        "season_code": season_code,
        "la_liga_matches": len(parsed["la_liga"]),
        "segunda_matches": len(parsed["segunda"]),
    }
