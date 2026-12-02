"""Fixtures compartidos para los tests de la capa IA."""
import json
import re
import threading
import time
from dataclasses import replace

import pytest

from src.ai.client import (
    LLMConnectionError,
    LLMJSONError,
    LLMTimeoutError,
)
from src.ai.schemas import AnalysisOutcome, AnalysisResult
from src.ai.settings import AISettings


@pytest.fixture
def settings():
    return AISettings(
        model="test-model",
        concurrency=2,
        adjustment_limit=6.0,
        max_deviation=8.0,
        weight=0.7,
        min_data_quality=0.4,
        debate_rounds=1,
    )


@pytest.fixture
def historical_matches():
    return [
        {
            "id": 1,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 1,
            "date": "2026-01-10T20:00:00",
        },
        {
            "id": 2,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 1,
            "away_score": 0,
            "date": "2026-01-17T20:00:00",
        },
        {
            "id": 3,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 0,
            "date": "2026-01-24T20:00:00",
        },
        {
            "id": 4,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 3,
            "away_score": 1,
            "date": "2026-01-31T20:00:00",
        },
        {
            "id": 5,
            "home_team_name": "Away",
            "away_team_name": "Home",
            "home_score": 0,
            "away_score": 2,
            "date": "2026-02-07T20:00:00",
        },
        {
            "id": 6,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 2,
            "date": "2026-02-14T20:00:00",
        },
        {
            "id": 7,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 1,
            "away_score": 1,
            "date": "2026-02-21T20:00:00",
        },
        {
            "id": 8,
            "home_team_name": "Home",
            "away_team_name": "Away",
            "home_score": 2,
            "away_score": 0,
            "date": "2026-02-28T20:00:00",
        },
    ]


@pytest.fixture
def matches_raw():
    return [
        {
            "id": 1,
            "home_team_id": 1,
            "home_team_name": "Home",
            "away_team_id": 2,
            "away_team_name": "Away",
            "home_score": 2,
            "away_score": 0,
            "date": "2026-01-10T20:00:00",
            "league": "La Liga",
        },
        {
            "id": 2,
            "home_team_id": 2,
            "home_team_name": "Away",
            "away_team_id": 1,
            "away_team_name": "Home",
            "home_score": 1,
            "away_score": 1,
            "date": "2026-01-17T20:00:00",
            "league": "La Liga",
        },
        {
            "id": 3,
            "home_team_id": 1,
            "home_team_name": "Home",
            "away_team_id": 2,
            "away_team_name": "Away",
            "home_score": 0,
            "away_score": 1,
            "date": "2026-01-24T20:00:00",
            "league": "La Liga",
        },
        {
            "id": 4,
            "home_team_id": 2,
            "home_team_name": "Away",
            "away_team_id": 1,
            "away_team_name": "Home",
            "home_score": 0,
            "away_score": 2,
            "date": "2026-01-31T20:00:00",
            "league": "La Liga",
        },
    ]


@pytest.fixture
def context_data(historical_matches):
    from src.ai.context import ContextData

    baseline = [
        {
            "match_info": {
                "home_team": "Home",
                "away_team": "Away",
                "date": "2026-03-01T14:00:00",
            },
            "prediction": "1",
            "confidence": 48.2,
            "probabilities": {"home": 48.2, "draw": 27.1, "away": 24.7},
            "quiniela_match_number": 1,
            "factors": {"predicted_score": "1-0"},
            "losilla_data": {"jugados": {"1": 50}},
        },
        {
            "match_info": {
                "home_team": "Home",
                "away_team": "Away",
                "date": "2026-03-02T14:00:00",
            },
            "prediction": "1",
            "confidence": 48.2,
            "probabilities": {"home": 48.2, "draw": 27.1, "away": 24.7},
            "quiniela_match_number": 2,
            "factors": {"predicted_score": "1-0"},
        },
    ]
    quiniela = [
        {
            "numero": "1",
            "equipo_local": "Home",
            "equipo_visitante": "Away",
            "equipo_local_normalizado": "Home",
            "equipo_visitante_normalizado": "Away",
        },
        {
            "numero": "2",
            "equipo_local": "Home",
            "equipo_visitante": "Away",
            "equipo_local_normalizado": "Home",
            "equipo_visitante_normalizado": "Away",
        },
    ]
    standings = [
        {
            "position": 1,
            "team_name": "Home",
            "points": 50,
            "matches_played": 25,
            "wins": 15,
            "draws": 5,
            "losses": 5,
            "goals_for": 40,
            "goals_against": 20,
        },
        {
            "position": 2,
            "team_name": "Away",
            "points": 40,
            "matches_played": 25,
            "wins": 11,
            "draws": 7,
            "losses": 7,
            "goals_for": 30,
            "goals_against": 25,
        },
    ]
    return ContextData(
        baseline=baseline,
        quiniela=quiniela,
        standings=standings,
        historical_matches=historical_matches,
        news={},
        global_matches=[],
        league_by_team={"Home": "La Liga", "Away": "La Liga"},
    )


def _analysis_payload(match_id):
    return {
        "match_id": match_id,
        "recommended_sign": "1",
        "confidence": 60,
        "adjustments": {"1": 3.0, "X": -1.5, "2": -1.5},
        "reasoning": "ok",
        "key_factors": [],
        "risks": [],
        "data_gaps": [],
        "home_bias_assessment": "justified",
        "baseline_challenge": "El baseline está justificado por la forma local.",
        "data_evidence": ["forma local"],
        "prior_knowledge": [],
        "used_prior": False,
    }


def _dossier_from_prompt(user):
    start = user.find("<dossier>") + len("<dossier>")
    end = user.find("</dossier>")
    return json.loads(user[start:end].strip())


@pytest.fixture
def dossier():
    return {
        "match_id": "q1",
        "quiniela_number": 1,
        "home_team": {"name": "Home"},
        "away_team": {"name": "Away"},
        "baseline": {
            "probabilities": {"1": 50.0, "X": 30.0, "2": 20.0},
            "recommended": "1",
        },
        "data_quality": {"score": 1.0},
    }


@pytest.fixture
def dossiers(dossier):
    return [dossier, {**dossier, "match_id": "q2", "quiniela_number": 2}]


@pytest.fixture
def baseline():
    return {
        "probabilities": {"1": 50.0, "X": 30.0, "2": 20.0},
        "recommended": "1",
        "confidence": 48.2,
    }


@pytest.fixture
def quality():
    return {"score": 1.0}


@pytest.fixture
def low_quality():
    return {"score": 0.2}


@pytest.fixture
def outcome():
    return AnalysisOutcome(
        match_id="q1",
        result=AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
        ),
        latency_ms=10,
    )


@pytest.fixture
def extreme_outcome():
    return AnalysisOutcome(
        match_id="q1",
        result=AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=90,
            adjustments={"1": 20.0, "X": -30.0, "2": 10.0},
            reasoning="extremo",
        ),
    )


@pytest.fixture
def changed_sign_outcome():
    return AnalysisOutcome(
        match_id="q1",
        result=AnalysisResult(
            match_id="q1",
            recommended_sign="X",
            confidence=60,
            adjustments={"1": -1.5, "X": 3.0, "2": -1.5},
            reasoning="cambio de signo",
            revised=True,
        ),
        sign_changed=True,
    )


@pytest.fixture
def failed_outcome():
    return AnalysisOutcome(match_id="q1", result=None, error="boom")


@pytest.fixture
def outcomes(outcome):
    return [
        outcome,
        AnalysisOutcome(
            match_id="q2",
            result=AnalysisResult(
                match_id="q2",
                recommended_sign="X",
                confidence=55,
                adjustments={"1": -1.0, "X": 2.0, "2": -1.0},
                reasoning="ok",
            ),
            latency_ms=10,
        ),
    ]


@pytest.fixture
def settings_no_debate(settings):
    return replace(settings, debate_rounds=0)


@pytest.fixture
def finals(outcomes, baseline, quality, settings):
    from src.ai.aggregator import aggregate

    return [aggregate(baseline, outcome, quality, settings) for outcome in outcomes]


@pytest.fixture
def records(dossiers, outcomes, finals):
    from src.ai.report import build_match_record

    return [
        build_match_record(dossier, outcome, final)
        for dossier, outcome, final in zip(dossiers, outcomes, finals)
    ]


@pytest.fixture
def report(dossiers, outcomes, finals, settings):
    from src.ai.report import build_report

    return build_report(
        45, settings, outcomes, finals, dossiers, elapsed_seconds=12.5
    )


class FakeClient:
    def chat_json(self, system, user):
        dossier = _dossier_from_prompt(user)
        return _analysis_payload(dossier["match_id"])


class BadClient:
    def chat_json(self, system, user):
        return "not json"


class WrongIdClient:
    def chat_json(self, system, user):
        return _analysis_payload("q99")


class TimeoutClient:
    def chat_json(self, system, user):
        raise LLMTimeoutError("timeout de prueba")


class ConnectionErrorClient:
    def chat_json(self, system, user):
        raise LLMConnectionError("servidor caído")


class RepairClient:
    def __init__(self):
        self.calls = 0
        self.lock = threading.Lock()

    def chat_json(self, system, user):
        with self.lock:
            self.calls += 1
            call_number = self.calls
        if call_number == 1:
            raise LLMJSONError("json roto", raw="not json")
        dossier = _dossier_from_prompt(user)
        return _analysis_payload(dossier["match_id"])


class SchemaRepairClient:
    def __init__(self):
        self.calls = 0
        self.lock = threading.Lock()

    def chat_json(self, system, user):
        with self.lock:
            self.calls += 1
            call_number = self.calls
        if call_number == 1:
            payload = _analysis_payload("q1")
            payload["adjustments"] = {"1": 0.0, "X": 0.0, "2": -6.0}
            return payload
        dossier = _dossier_from_prompt(user)
        return _analysis_payload(dossier["match_id"])


class TrackingClient:
    def __init__(self):
        self.calls = 0
        self.active = 0
        self.max_concurrent = 0
        self.lock = threading.Lock()

    def chat_json(self, system, user):
        with self.lock:
            self.calls += 1
            self.active += 1
            self.max_concurrent = max(self.max_concurrent, self.active)
        try:
            time.sleep(0.01)
            dossier = _dossier_from_prompt(user)
            return _analysis_payload(dossier["match_id"])
        finally:
            with self.lock:
                self.active -= 1


class RevisingClient:
    def chat_json(self, system, user):
        match = re.search(r'"match_id":\s*"([^"]+)"', user)
        match_id = match.group(1) if match else "q1"
        return {
            "match_id": match_id,
            "recommended_sign": "X",
            "confidence": 55,
            "adjustments": {"1": -2.0, "X": 3.0, "2": -1.0},
            "reasoning": "revisado",
            "key_factors": [],
            "risks": [],
            "data_gaps": [],
            "revised": True,
        }


@pytest.fixture
def fake_client():
    return FakeClient()


@pytest.fixture
def bad_client():
    return BadClient()


@pytest.fixture
def wrong_id_client():
    return WrongIdClient()


@pytest.fixture
def timeout_client():
    return TimeoutClient()


@pytest.fixture
def connection_error_client():
    return ConnectionErrorClient()


@pytest.fixture
def repair_client():
    return RepairClient()


@pytest.fixture
def schema_repair_client():
    return SchemaRepairClient()


@pytest.fixture
def tracking_client():
    return TrackingClient()


@pytest.fixture
def revising_client():
    return RevisingClient()
