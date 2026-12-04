"""Tests del proveedor actual de históricos (football-data.co.uk)."""
from datetime import datetime
import json

import pytest

from src.scrapers.football_data_uk import (
    current_season_code,
    refresh_historical_data,
)


LA_LIGA_CSV = """Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR
SP1,15/08/2026,18:30,Alaves,Getafe,3,0,H
SP1,16/08/2026,20:00,Vallecano,Sevilla,1,1,D
SP1,17/08/2026,19:00,Getafe,Vallecano,0,2,A
"""

SEGUNDA_CSV = """Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR
SP2,15/08/2026,16:00,Andorra,Ceuta,5,1,H
SP2,16/08/2026,18:00,Burgos,Sabadell,0,0,D
"""


def _fake_fetch(url):
    if "SP1.csv" in url:
        return LA_LIGA_CSV
    if "SP2.csv" in url:
        return SEGUNDA_CSV
    raise AssertionError(url)


def test_current_season_code_handles_mid_season_and_new_year():
    assert current_season_code(datetime(2026, 12, 4)) == "2627"
    assert current_season_code(datetime(2027, 1, 1)) == "2627"
    assert current_season_code(datetime(2027, 8, 1)) == "2728"


def test_refresh_historical_data_parses_matches_and_standings(tmp_path):
    result = refresh_historical_data(
        data_dir=tmp_path,
        season_code="2627",
        fetch=_fake_fetch,
    )

    assert result["la_liga_matches"] == 3
    assert result["segunda_matches"] == 2

    la_liga = json.loads(
        (tmp_path / "la_liga_all_matches.json").read_text(encoding="utf-8")
    )
    assert len(la_liga) == 3
    assert la_liga[0]["home_team_name"] == "Deportivo Alavés"
    assert la_liga[0]["away_team_name"] == "Getafe"
    assert la_liga[0]["home_score"] == 3
    assert la_liga[0]["date"] == "2026-08-15T18:30:00"
    assert la_liga[0]["league"] == "La Liga"

    standings = json.loads(
        (tmp_path / "la_liga_standings.json").read_text(encoding="utf-8")
    )
    assert standings[0]["team_name"] == "Rayo Vallecano"
    assert standings[0]["points"] == 4
    assert standings[0]["matches_played"] == 2
    assert standings[0]["position"] == 1

    segunda = json.loads(
        (tmp_path / "segunda_all_matches.json").read_text(encoding="utf-8")
    )
    assert segunda[0]["home_team_name"] == "FC Andorra"
    assert segunda[0]["league"] == "Segunda"


def test_refresh_historical_data_rejects_empty_csv(tmp_path):
    empty = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR\n"

    def empty_fetch(url):
        return empty

    with pytest.raises(ValueError, match="Sin partidos"):
        refresh_historical_data(
            data_dir=tmp_path,
            season_code="2627",
            fetch=empty_fetch,
        )
