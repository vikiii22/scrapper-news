"""Descarga automática de la jornada actual desde Quiniela15.

La página de pronóstico es HTML estático con un enlace de análisis por partido.
Se usa esa lista ordenada como fuente de verdad del boleto y se completan las
fechas leyendo cada página de partido. Si algo falla, el llamador puede seguir
con los JSON locales.
"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin

import httpx

from src.utils.normalizers import normalize_team_name, remove_accents


BASE_URL = "https://www.quiniela15.com"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9",
}

_ANALYSIS_RE = re.compile(
    r'<a[^>]*href="(?P<href>/partido/[^"]+)"[^>]*>\s*'
    r"Análisis\s+(?P<text>[^<]+?)\s*<",
    re.IGNORECASE | re.DOTALL,
)
_JORNADA_RE = re.compile(r"jornada\s+(\d+)", re.IGNORECASE)
_JORNADA_LINK_RE = re.compile(r"/pronostico-quiniela/(\d+)")
_DATE_RE = re.compile(
    r"el d.a (\d{1,2}) de (\w+) de (\d{4}) / (\d{2}:\d{2})h",
    re.IGNORECASE,
)
_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
_DAY_NAMES = ["LUN", "MAR", "MIE", "JUE", "VIE", "SAB", "DOM"]
_ALIASES = {
    "R. Santander": "Real Racing Club",
    "At. Madrid": "Atlético Madrid",
}


def _get(url: str) -> str:
    response = httpx.get(
        url,
        headers=HEADERS,
        timeout=20.0,
        follow_redirects=True,
    )
    response.raise_for_status()
    response.encoding = "utf-8"
    return response.text


def _extract_jornada(html: str) -> int:
    match = _JORNADA_RE.search(html)
    if match:
        return int(match.group(1))
    match = _JORNADA_LINK_RE.search(html)
    if match:
        return int(match.group(1))
    raise ValueError("No se pudo determinar el número de jornada")


def _canonical_team(name: str) -> str:
    return normalize_team_name(_ALIASES.get(name, name))


def _fallback_datetime(now: datetime | None = None) -> datetime:
    now = now or datetime.now()
    days_ahead = (5 - now.weekday()) % 7
    if days_ahead == 0 and now.hour >= 20:
        days_ahead = 7
    target = now + timedelta(days=days_ahead)
    return target.replace(hour=12, minute=0, second=0, microsecond=0)


def _parse_match_datetime(html: str, fallback: datetime) -> datetime:
    match = _DATE_RE.search(html)
    if not match:
        return fallback

    day, month_name, year, clock = match.groups()
    month = _MONTHS.get(remove_accents(month_name).lower())
    if month is None:
        return fallback

    hour, minute = clock.split(":")
    try:
        return datetime(
            int(year), month, int(day), int(hour), int(minute)
        )
    except ValueError:
        return fallback


def _format_horario(match_datetime: datetime) -> str:
    day = _DAY_NAMES[match_datetime.weekday()]
    return f"{day}\n{match_datetime.strftime('%H:%M')}"


def _match_id(href: str) -> int:
    match = re.search(r"/(\d+)$", href)
    if match:
        return int(match.group(1))
    return 0


def fetch_current_quiniela(
    base_url: str = BASE_URL,
    fetch=None,
    delay: float = 0.2,
):
    """Devuelve ``(jornada, partidos)`` desde la página de pronóstico actual."""
    fetch = fetch or _get
    root_html = fetch(f"{base_url}/pronostico-quiniela")
    jornada = _extract_jornada(root_html)
    links = _ANALYSIS_RE.findall(root_html)

    if len(links) != 15:
        raise ValueError(
            f"Se esperaban 15 partidos de quiniela, se encontraron {len(links)}"
        )

    fallback = _fallback_datetime()
    matches = []
    for index, (href, text) in enumerate(links, start=1):
        if " - " not in text:
            raise ValueError(f"No se pudo separar el partido: {text!r}")
        home, away = [part.strip() for part in text.split(" - ", 1)]
        match_url = urljoin(base_url, href)

        match_datetime = fallback
        try:
            match_datetime = _parse_match_datetime(fetch(match_url), fallback)
        except Exception:
            pass
        if delay:
            time.sleep(delay)

        matches.append(
            {
                "numero": str(index),
                "jornada": jornada,
                "equipo_local": home,
                "equipo_visitante": away,
                "equipo_local_normalizado": _canonical_team(home),
                "equipo_visitante_normalizado": _canonical_team(away),
                "horario": _format_horario(match_datetime),
                "match_datetime": match_datetime.isoformat(),
                "match_url": match_url,
                "match_id": _match_id(href),
            }
        )

    return jornada, matches


def _load_league_map(data_dir: Path) -> dict[str, str]:
    league_map = {}
    for filename, league in (
        ("la_liga_standings.json", "La Liga"),
        ("segunda_standings.json", "Segunda"),
    ):
        path = data_dir / filename
        if not path.exists():
            continue
        for row in json.loads(path.read_text(encoding="utf-8")):
            team = normalize_team_name(row.get("team_name", ""))
            if team:
                league_map[team] = league
    return league_map


def _league_for(home: str, away: str, league_map: dict[str, str]) -> str:
    return (
        league_map.get(home)
        or league_map.get(away)
        or "La Liga"
    )


def _write_json(path: Path, payload) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def refresh_local_quiniela(
    data_dir=None,
    fetch=None,
    delay: float = 0.2,
):
    """Descarga la jornada actual y actualiza los JSON locales de la app."""
    from src.config.settings import RAW_DATA_DIR

    data_dir = Path(data_dir) if data_dir is not None else RAW_DATA_DIR
    jornada, matches = fetch_current_quiniela(fetch=fetch, delay=delay)
    league_map = _load_league_map(data_dir)

    quiniela = []
    la_liga = []
    segunda = []

    for index, match in enumerate(matches, start=1):
        quiniela.append(
            {
                "numero": match["numero"],
                "jornada": jornada,
                "equipo_local": match["equipo_local"],
                "equipo_visitante": match["equipo_visitante"],
                "equipo_local_normalizado": match[
                    "equipo_local_normalizado"
                ],
                "equipo_visitante_normalizado": match[
                    "equipo_visitante_normalizado"
                ],
                "horario": match["horario"],
            }
        )

        league = _league_for(
            match["equipo_local_normalizado"],
            match["equipo_visitante_normalizado"],
            league_map,
        )
        upcoming = {
            "id": match["match_id"] or 900000 + index,
            "round": jornada,
            "date": match["match_datetime"].replace("T", " "),
            "home_team_name": match["equipo_local_normalizado"],
            "home_team_id": 900000 + index * 2,
            "away_team_name": match["equipo_visitante_normalizado"],
            "away_team_id": 900000 + index * 2 + 1,
            "status": "Not started",
            "lineups": {},
        }
        if league == "Segunda":
            segunda.append(upcoming)
        else:
            la_liga.append(upcoming)

    _write_json(data_dir / "quiniela_matches.json", quiniela)
    _write_json(data_dir / "la_liga_next_matches.json", la_liga)
    _write_json(data_dir / "segunda_next_matches.json", segunda)
    return jornada, len(quiniela)
