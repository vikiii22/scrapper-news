"""Tests del importador automático de la jornada desde Quiniela15."""
import json
from pathlib import Path

import pytest

from src.scrapers.quiniela15 import (
    fetch_current_quiniela,
    refresh_local_quiniela,
)


PAIRS = [
    ("R. Santander", "Deportivo"),
    ("Rayo", "Levante"),
    ("Villarreal", "R. Sociedad"),
    ("Barcelona", "Celta"),
    ("Osasuna", "Elche"),
    ("Athletic", "Real Madrid"),
    ("Getafe", "Valencia"),
    ("At. Madrid", "Betis"),
    ("Burgos", "Cádiz"),
    ("Castellón", "Almería"),
    ("Ceuta", "Albacete"),
    ("Córdoba", "Las Palmas"),
    ("Sabadell", "Eibar"),
    ("Sporting Gijón", "Granada"),
    ("Sevilla", "Málaga"),
]


def _root_html(pairs=PAIRS):
    links = "\n".join(
        f'<a href="/partido/team-{i}-vs-team-{i}/{600000 + i}">'
        f"Análisis {home} - {away}</a>"
        for i, (home, away) in enumerate(pairs, start=1)
    )
    return f"<html><title>Jornada 27 | Quiniela15</title>{links}</html>"


def _match_html():
    return (
        "<html><body>"
        "El partido se jugará el día 5 de diciembre de 2026 / 21:00h "
        "(Sábado 21:00)."
        "</body></html>"
    )


def _fake_fetch(url):
    if url.endswith("/pronostico-quiniela"):
        return _root_html()
    return _match_html()


def test_fetch_current_quiniela_parses_all_matches_in_order():
    jornada, matches = fetch_current_quiniela(fetch=_fake_fetch, delay=0)

    assert jornada == 27
    assert len(matches) == 15
    assert matches[0]["numero"] == "1"
    assert matches[0]["equipo_local_normalizado"] == "Real Racing Club"
    assert matches[0]["equipo_visitante_normalizado"] == "Deportivo La Coruña"
    assert matches[7]["equipo_local_normalizado"] == "Atlético Madrid"
    assert matches[0]["match_datetime"].startswith("2026-12-05T21:00")


def test_refresh_local_quiniela_writes_current_data(tmp_path):
    (tmp_path / "la_liga_standings.json").write_text(
        json.dumps([{"team_name": "Rayo Vallecano"}, {"team_name": "Sevilla"}]),
        encoding="utf-8",
    )
    (tmp_path / "segunda_standings.json").write_text(
        json.dumps(
            [{"team_name": "Eibar"}, {"team_name": "Real Racing Club"}]
        ),
        encoding="utf-8",
    )

    jornada, total = refresh_local_quiniela(
        data_dir=tmp_path, fetch=_fake_fetch, delay=0
    )

    assert jornada == 27
    assert total == 15
    quiniela = json.loads(
        (tmp_path / "quiniela_matches.json").read_text(encoding="utf-8")
    )
    assert len(quiniela) == 15
    assert quiniela[0]["jornada"] == 27
    assert quiniela[0]["equipo_local_normalizado"] == "Real Racing Club"

    la_liga = json.loads(
        (tmp_path / "la_liga_next_matches.json").read_text(encoding="utf-8")
    )
    segunda = json.loads(
        (tmp_path / "segunda_next_matches.json").read_text(encoding="utf-8")
    )
    assert len(la_liga) + len(segunda) == 15
    assert any(m["home_team_name"] == "Rayo Vallecano" for m in la_liga)
    assert any(
        "Eibar" in (m["home_team_name"], m["away_team_name"])
        for m in segunda
    )


def test_fetch_current_quiniela_rejects_incomplete_page():
    def incomplete_fetch(url):
        if url.endswith("/pronostico-quiniela"):
            return _root_html(PAIRS[:14])
        return _match_html()

    with pytest.raises(ValueError, match="15"):
        fetch_current_quiniela(fetch=incomplete_fetch, delay=0)
