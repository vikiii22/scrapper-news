# Capa de analistas IA local — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir una capa local de 15 analistas IA que revisen cada partido de la Quiniela y ajusten, con límites y agregación determinista, las probabilidades del motor actual.

**Architecture:** El pipeline existente genera `app/api/predictions.json` (el baseline que consume la app). La capa IA lo lee, construye un dossier por partido con las señales ya recolectadas, ejecuta 15 análisis concurrentes contra un servidor LLM local, hace una ronda de contraste y agrega los ajustes fuera del modelo. Nunca sobrescribe el baseline y falla de forma segura. Antes de todo esto, un commit separado corrige el `status` de los históricos para que el Poisson use la forma real.

**Tech Stack:** Python 3.12, `httpx`, `pydantic` v2, `pytest`, Ollama (API OpenAI-compatible) o `llama-server`.

**Spec:** `docs/superpowers/specs/2026-12-02-ai-analyst-layer-design.md`

## Global Constraints

- Python 3.12 en Windows; no se añaden servicios cloud.
- Todo el tráfico LLM va a `localhost`.
- No se sobrescribe `app/api/predictions.json`.
- El baseline de referencia es el de la app (`app/api/predictions.json`), no el `data/processed/upcoming_match_predictions.json` obsoleto.
- Los partidos históricos se marcan `MatchStatus.FINISHED` en un commit separado antes de la capa IA.
- Límites exactos: `AI_ADJUSTMENT_LIMIT=6.0`, `AI_MAX_DEVIATION=8.0`, `AI_WEIGHT=0.7`, `AI_MIN_DATA_QUALITY=0.4`.
- `LLM_CONCURRENCY=3`, `LLM_NUM_CTX=4096`, `LLM_TEMPERATURE=0.2`, `AI_SEED=42`.
- 15 partidos: todos se procesan o se marcan explícitamente; nunca se descarta uno en silencio.
- La salida del LLM nunca es la probabilidad final: siempre pasa por el agregador.
- JSON UTF-8, nombres de equipo tal cual llegan del scraping.
- Tests sin red; los tests contra modelo real se marcan `@pytest.mark.llm`.

## Fixtures compartidos

Crear `tests/test_ai/conftest.py` con estos valores exactos para que las aserciones no dependan de datos inventados por el implementador:

- `settings`: `AISettings(model="test-model", concurrency=2, adjustment_limit=6.0, max_deviation=8.0, weight=0.7, min_data_quality=0.4, debate_rounds=1)`.
- `baseline`: `{"probabilities": {"1": 50.0, "X": 30.0, "2": 20.0}, "recommended": "1"}`.
- `quality`: `{"score": 1.0, "warnings": []}`; `low_quality`: `{"score": 0.3, "warnings": ["pocos datos"]}`.
- `dossier`: `{"match_id": "q1", "quiniela_number": 1, "home_team": {"name": "Home"}, "away_team": {"name": "Away"}, "baseline": {"probabilities": {"1": 50.0, "X": 30.0, "2": 20.0}, "recommended": "1"}, "data_quality": {"score": 1.0}}`.
- `context_data`: 2 entradas de baseline (`q1`, `q2`) con `quiniela_match_number` 1 y 2, 2 partidos de Quiniela, standings con `Home`/`Away`, 8 partidos históricos y `news={}`. Las entradas de baseline usan `{"home": 48.2, "draw": 27.1, "away": 24.7}` y `factors={"predicted_score": "1-0"}`.
- `baseline_path`: `tmp_path / "app" / "api" / "predictions.json"`, escrito por el fixture con el contenido de `context_data.baseline`.
- `historical_matches`: 8 dicts con `home_team_name`, `away_team_name`, `home_score`, `away_score`, `date`. Los últimos 5 de `Home`, del más reciente al más antiguo, son `W, D, L, W, W` con goles a favor `2, 1, 0, 2, 3` (media `1.6`).
- `outcome`: `AnalysisOutcome(match_id="q1", result=AnalysisResult(match_id="q1", recommended_sign="1", confidence=60, adjustments={"1": 3.0, "X": -1.5, "2": -1.5}, reasoning="ok"))`.
- `outcomes`: `[outcome, AnalysisOutcome(match_id="q2", result=AnalysisResult(match_id="q2", recommended_sign="X", confidence=55, adjustments={"1": -1.0, "X": 2.0, "2": -1.0}, reasoning="ok"))]`.
- `dossiers`: `[dossier, {**dossier, "match_id": "q2", "quiniela_number": 2}]`.
- `finals`: dos `FinalPrediction` con `ai_status="applied"`, probabilidades que suman 100 y `adjustment_applied` centrado.
- `records`: dos dicts con `match_info`, `baseline`, `ai_analysis`, `debate`, `final_probabilities`, `final_prediction`, `data_quality`, `flags`, `ai_status`.
- `report`: dict mínimo con `matches_total=2`, `applied=2`, `skipped=0`, `failed=0`, `model`, `warnings=[]`.
- `settings_no_debate`: `dataclasses.replace(settings, debate_rounds=0)`.
- `extreme_outcome`: mismos datos con `adjustments={"1": 10.0, "X": -5.0, "2": -5.0}`.
- `changed_sign_outcome`: `outcome` con `result.recommended_sign="X"` y `sign_changed=True`.
- `failed_outcome`: `AnalysisOutcome(match_id="q1", result=None, error="boom")`.
- `fake_client`: devuelve JSON válido con el `match_id` del dossier. `bad_client`: devuelve `"not json"`. `tracking_client`: cuenta llamadas y concurrencia máxima. `revising_client`: devuelve `recommended_sign="X"` y `revised=True`.

## Review Focus

1. **JSON envuelto en markdown o prose** → `extract_json` debe extraerlo, no romper. Test en Task 2.
2. **Ajustes fuera de rango o que no suman cero** → clamp y centrado, probabilidades siempre válidas. Tests en Task 8.
3. **Datos faltantes (sin cuotas, Losilla, bajas o xG)** → `data_quality` bajo, `skip_ai`, sin inventar. Tests en Tasks 4 y 8.
4. **Servidor caído o timeout a mitad** → reintentos acotados, error claro y ninguna salida parcial. Tests en Tasks 2 y 10.
5. **`match_id` incorrecto, duplicado o menos de 15 partidos** → rechazo/flag, sin desalinear el boleto. Tests en Tasks 5, 6 y 10.
6. **Baseline equivocado o Poisson desactivado** → Task 0 corrige el `status` con test; Task 3 enriquece el JSON de la app; Task 5 falla con mensaje claro si no existe.
7. **Conflicto entre clamp, suma cero y tope de desviación** → precedencia explícita y tests de tolerancia en Task 8.
8. **Debate que mueve el resultado sin control** → se aplica el revisado, shrink `0.6` si cambia el signo, original conservado en el informe. Tests en Task 8.
9. **Ratings de bajas inventados** → `rating: null`, `confidence: "low"` y `has_injuries` solo si hay dato real. Test en Task 5.

---

### Task 0: Fix del histórico FINISHED (prerrequisito, commit separado)

**Files:**
- Modify: `src/models/match.py` (añadir `match_from_raw`)
- Modify: `scripts/analyze_quiniela.py` (creación de históricos, ~líneas 68-80)
- Modify: `scripts/generate_predictions.py` (creación de históricos, ~líneas 82-97)
- Test: `tests/test_models/test_match_factory.py`

**Interfaces:**
- Consumes: `Match`, `Team`, `MatchStatus`.
- Produces: `match_from_raw(raw: dict, status: MatchStatus = MatchStatus.SCHEDULED) -> Match`.

- [ ] **Step 1: Write the failing factory test**

```python
def test_match_from_raw_sets_finished_status_and_result():
    raw = {
        "id": 1, "home_team_name": "Home", "home_team_id": 10,
        "away_team_name": "Away", "away_team_id": 20,
        "date": "2026-02-01 20:00:00", "league": "La Liga",
        "home_score": 2, "away_score": 1,
    }
    match = match_from_raw(raw, status=MatchStatus.FINISHED)
    assert match.status is MatchStatus.FINISHED
    assert match.result == "1"

def test_engine_counts_finished_history():
    history = [match_from_raw({...}, status=MatchStatus.FINISHED)]
    engine = PredictionEngine(history, [])
    assert engine._get_recent_team_metrics("Home")["matches_analyzed"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_models/test_match_factory.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `match_from_raw` in `src/models/match.py`**

Parsea `id`, equipos, `date` con `datetime.fromisoformat`, `league`, scores y el `status` recibido. No interpreta el estado del raw: el llamador decide si es histórico (`FINISHED`) o próximo (`SCHEDULED`).

- [ ] **Step 4: Use the factory in both scripts**

En `scripts/analyze_quiniela.py` y `scripts/generate_predictions.py`, sustituye la creación manual de `Match` para partidos históricos por `match_from_raw(m, status=MatchStatus.FINISHED)`. No cambies la creación del partido objetivo (debe seguir `SCHEDULED`).

- [ ] **Step 5: Run tests and compile checks**

Run: `pytest tests/test_models/test_match_factory.py -v`
Expected: PASS.

Run: `python -m py_compile scripts/analyze_quiniela.py scripts/generate_predictions.py`
Expected: exit 0.

- [ ] **Step 6: Commit (separado del resto)**

```bash
git add src/models/match.py scripts/analyze_quiniela.py scripts/generate_predictions.py tests/test_models/test_match_factory.py
git commit -m "fix: mark historical matches as finished so Poisson uses real form"
```

---

### Task 1: Configuración y esquemas

**Files:**
- Create: `src/ai/__init__.py`
- Create: `src/ai/settings.py`
- Create: `src/ai/schemas.py`
- Create: `tests/test_ai/__init__.py`
- Test: `tests/test_ai/test_settings.py`
- Test: `tests/test_ai/test_schemas.py`

**Interfaces:**
- Consumes: nada.
- Produces: `AISettings.from_env(env: Mapping[str, str] | None = None) -> AISettings`; `Adjustments`; `AnalysisResult`; `AnalysisOutcome`; `FinalPrediction`.

- [ ] **Step 1: Write the failing settings test**

```python
def test_settings_defaults_and_env_override():
    settings = AISettings.from_env({})
    assert settings.concurrency == 3
    assert settings.adjustment_limit == 6.0
    assert settings.max_deviation == 8.0

    overridden = AISettings.from_env({"LLM_CONCURRENCY": "2", "AI_ADJUSTMENT_LIMIT": "5"})
    assert overridden.concurrency == 2
    assert overridden.adjustment_limit == 5.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_settings.py -v`
Expected: FAIL with `ModuleNotFoundError` or `ImportError`.

- [ ] **Step 3: Implement `src/ai/settings.py`**

`AISettings` es un `@dataclass(frozen=True)` con los defaults del spec. `from_env` parsea bools (`true/1/yes`), ints y floats, y lanza `ValueError` si `concurrency < 1`, `adjustment_limit <= 0`, `max_deviation <= 0` o `min_data_quality` fuera de `[0, 1]`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ai/test_settings.py -v`
Expected: PASS.

- [ ] **Step 5: Write the failing schema test**

```python
def test_analysis_result_accepts_aliases_and_rejects_bad_sign():
    result = AnalysisResult.model_validate({
        "match_id": "q1",
        "recommended_sign": "1",
        "confidence": 62,
        "adjustments": {"1": 3.0, "X": -1.5, "2": -1.5},
        "reasoning": "ok",
        "key_factors": [],
        "risks": [],
        "data_gaps": [],
    })
    assert result.adjustments.one == 3.0
    assert result.adjustments.model_dump(by_alias=True)["X"] == -1.5

    with pytest.raises(ValidationError):
        AnalysisResult.model_validate({**result.model_dump(by_alias=True), "recommended_sign": "3"})
```

- [ ] **Step 6: Run test to verify it fails**

Run: `pytest tests/test_ai/test_schemas.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 7: Implement `src/ai/schemas.py`**

`Adjustments` usa alias `"1"`, `"X"`, `"2"` y `extra="forbid"`. `AnalysisResult` valida `confidence` en `[0, 100]`, `reasoning` de 1 a 1200 caracteres y listas de máximo 5. `AnalysisOutcome` es una dataclass con `match_id`, `result: AnalysisResult | None`, `error: str | None`, `latency_ms: int` y `sign_changed: bool = False`. `FinalPrediction` es una dataclass con `match_id`, `probabilities: dict[str, float]`, `prediction: str`, `confidence: float`, `ai_status: str`, `adjustment_applied: dict[str, float]` y `flags: list[str]`.

- [ ] **Step 8: Run test to verify it passes**

Run: `pytest tests/test_ai/test_schemas.py -v`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add src/ai/__init__.py src/ai/settings.py src/ai/schemas.py tests/test_ai/
git commit -m "feat(ai): add settings and schemas for analyst layer"
```

---

### Task 2: Extracción de JSON y cliente LLM

**Files:**
- Create: `src/ai/json_utils.py`
- Create: `src/ai/client.py`
- Test: `tests/test_ai/test_client.py`

**Interfaces:**
- Consumes: `AISettings`.
- Produces: `extract_json(text: str) -> dict`; `LLMClient(settings).chat_json(system: str, user: str) -> dict`; `LLMError`.

- [ ] **Step 1: Write the failing extraction tests**

```python
@pytest.mark.parametrize("raw", [
    '{"a": 1}',
    '```json\n{"a": 1}\n```',
    'Aquí está:\n{"a": 1}\nFin.',
])
def test_extract_json_variants(raw):
    assert extract_json(raw) == {"a": 1}

def test_extract_json_raises_on_garbage():
    with pytest.raises(ValueError):
        extract_json("no hay json")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_client.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `extract_json`**

Quita fences de markdown, busca el primer `{` y el último `}`, parsea el substring con `json.loads` y lanza `ValueError` si no hay objeto válido.

- [ ] **Step 4: Write the failing client tests**

```python
def test_chat_json_posts_expected_payload(monkeypatch, settings):
    captured = {}
    def fake_post(url, json, headers, timeout):
        captured.update({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})
    monkeypatch.setattr(httpx, "post", fake_post)

    assert LLMClient(settings).chat_json("sys", "user") == {"ok": True}
    assert captured["json"]["model"] == settings.model
    assert captured["json"]["messages"][0]["role"] == "system"
    assert captured["json"]["seed"] == settings.seed

def test_chat_json_retries_then_raises(monkeypatch, settings):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(500, text="boom"))
    with pytest.raises(LLMError):
        LLMClient(settings).chat_json("sys", "user")
```

- [ ] **Step 5: Run test to verify it fails**

Run: `pytest tests/test_ai/test_client.py -v`
Expected: FAIL with `ImportError` or `AttributeError`.

- [ ] **Step 6: Implement `LLMClient`**

`chat_json` hace `POST {base_url}/chat/completions` con `model`, `messages`, `temperature`, `max_tokens`, `seed` y `response_format={"type": "json_object"}`. Reintenta hasta `max_retries` en timeout, `429` y `5xx`; no reintenta en `4xx` salvo que el cuerpo mencione `response_format`, en cuyo caso reintenta una vez sin ese campo. Lanza `LLMError` con el último error. `num_ctx` no se envía por request: se configura en el servidor (`OLLAMA_CONTEXT_LENGTH`).

- [ ] **Step 7: Run test to verify it passes**

Run: `pytest tests/test_ai/test_client.py -v`
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add src/ai/json_utils.py src/ai/client.py tests/test_ai/test_client.py
git commit -m "feat(ai): add local LLM client with JSON extraction and retries"
```

---

### Task 3: Baseline de la app enriquecido

**Files:**
- Create: `src/ai/baseline.py`
- Test: `tests/test_ai/test_baseline.py`
- Modify: `src/models/quiniela.py` (añadir `match_number` a `QuinielaBet`)
- Modify: `src/analysis/quiniela.py` (propagar el número)
- Modify: `scripts/analyze_quiniela.py` (serialización, ~líneas 120-145)
- Test: `tests/test_analysis/test_quiniela_analyzer.py`

**Interfaces:**
- Consumes: `Prediction`, `QuinielaBet`.
- Produces: `prediction_to_baseline_entry(prediction: Prediction, quiniela_match_number: int | None) -> dict`; `QuinielaBet.match_number: int | None`.

- [ ] **Step 1: Write the failing serialization test**

```python
def test_baseline_entry_keeps_existing_fields_and_adds_factors():
    p = make_prediction(prob_home=48.2, prob_draw=27.1, prob_away=24.7)
    p.factors["predicted_score"] = "1-0"
    p.factors["losilla_data"] = {"jugados": {"1": 50}}
    entry = prediction_to_baseline_entry(p, 3)
    assert entry["quiniela_match_number"] == 3
    assert entry["probabilities"] == {"home": 48.2, "draw": 27.1, "away": 24.7}
    assert entry["factors"]["predicted_score"] == "1-0"
    assert entry["predicted_score"] == "1-0"
    assert entry["losilla_data"] == {"jugados": {"1": 50}}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_baseline.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `prediction_to_baseline_entry`**

Devuelve el diccionario que ya consume la app (`match_info`, `prediction`, `confidence`, `probabilities`, `losilla_data` opcional) y añade `quiniela_match_number`, `factors` y `predicted_score`. No cambia claves existentes.

- [ ] **Step 4: Write the failing analyzer test**

```python
def test_generate_quiniela_bets_preserves_match_number():
    analyzer = QuinielaAnalyzer(predictor=FakePredictor())
    ticket = analyzer.generate_quiniela_bets(
        [{"numero": "3", "equipo_local": "Home", "equipo_visitante": "Away"}],
        [{"id": 1, "home_team_id": 10, "home_team_name": "Home",
          "away_team_id": 20, "away_team_name": "Away",
          "date": "2026-03-21T14:00:00", "league": "La Liga"}],
    )
    assert ticket.bets[0].match_number == 3
```

- [ ] **Step 5: Run test to verify it fails**

Run: `pytest tests/test_analysis/test_quiniela_analyzer.py -v`
Expected: FAIL with `AttributeError: match_number`.

- [ ] **Step 6: Implement `match_number` and wire the baseline**

Añade `match_number: int | None = None` a `QuinielaBet`; en `generate_quiniela_bets`, pasa `match_number=match_number`. En `analyze_quiniela.py`, sustituye la construcción inline del `match_data` por `prediction_to_baseline_entry(p, bet.match_number)`.

- [ ] **Step 7: Run tests and compile checks**

Run: `pytest tests/test_ai/test_baseline.py tests/test_analysis/test_quiniela_analyzer.py -v`
Expected: PASS.

Run: `python -m py_compile scripts/analyze_quiniela.py src/analysis/quiniela.py src/models/quiniela.py`
Expected: exit 0.

- [ ] **Step 8: Commit**

```bash
git add src/ai/baseline.py src/models/quiniela.py src/analysis/quiniela.py scripts/analyze_quiniela.py tests/test_ai/test_baseline.py tests/test_analysis/test_quiniela_analyzer.py
git commit -m "feat(ai): enrich app baseline with factors and quiniela number"
```

---

### Task 4: Señales de equipo y calidad de datos

**Files:**
- Create: `src/ai/context.py`
- Test: `tests/test_ai/test_context.py`

**Interfaces:**
- Consumes: listas de partidos raw (`dict` con `home_team_name`, `away_team_name`, `home_score`, `away_score`, `date`) y standings.
- Produces: `summarize_form(...) -> dict`; `summarize_h2h(...) -> dict`; `rest_days(...) -> int | None`; `data_quality(...) -> dict`.

- [ ] **Step 1: Write the failing form test**

```python
def test_summarize_form_uses_last_five_and_team_perspective(historical_matches):
    form = summarize_form("Home", historical_matches, last_n=5)
    assert form["matches_analyzed"] == 5
    assert form["form_last_5"] == ["W", "D", "L", "W", "W"]
    assert form["goals_for_avg_5"] == pytest.approx(1.6)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_context.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `summarize_form`**

Filtra partidos del equipo con scores no nulos y `date < as_of` si se pasa, ordena por fecha descendente, toma `last_n` y calcula W/D/L desde la perspectiva del equipo, medias de goles y `matches_analyzed`. Soporta `venue_filter="home"|"away"`.

- [ ] **Step 4: Write the failing H2H and rest tests**

```python
def test_summarize_h2h_counts_home_perspective(historical_matches):
    h2h = summarize_h2h("Home", "Away", historical_matches, last_n=5)
    assert h2h["home_wins"] + h2h["draws"] + h2h["away_wins"] == len(h2h["last_5"])

def test_rest_days_returns_none_without_previous_match(historical_matches):
    assert rest_days("Unknown", datetime(2026, 3, 1), historical_matches) is None
```

- [ ] **Step 5: Implement `summarize_h2h` and `rest_days`**

`summarize_h2h` normaliza nombres, filtra enfrentamientos con scores, ordena y devuelve `last_5` en formato `"1"|"X"|"2"` desde la perspectiva del local actual. `rest_days` devuelve `(match_date - last_date).days` o `None`.

- [ ] **Step 6: Write the failing data quality test**

```python
def test_data_quality_penalizes_missing_signals():
    quality = data_quality(has_odds=False, has_losilla=False, has_injuries=False,
                           has_xg=False, matches_home=5, matches_away=5)
    assert quality["score"] == pytest.approx(0.5)
    assert quality["score"] >= 0.4

    low = data_quality(has_odds=False, has_losilla=False, has_injuries=False,
                       has_xg=False, matches_home=3, matches_away=3)
    assert low["score"] < 0.4
```

- [ ] **Step 7: Implement `data_quality`**

Fórmula exacta: `0.15` cuotas + `0.15` Losilla + `0.10` bajas/noticias + `0.10` xG + `0.25 * min(matches_home, 5) / 5` + `0.25 * min(matches_away, 5) / 5`. Devuelve flags y `warnings` legibles.

- [ ] **Step 8: Run tests to verify they pass**

Run: `pytest tests/test_ai/test_context.py -v`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add src/ai/context.py tests/test_ai/test_context.py
git commit -m "feat(ai): add team signal summaries and data quality scoring"
```

---

### Task 5: Carga de datos y construcción del dossier

**Files:**
- Modify: `src/ai/context.py`
- Test: `tests/test_ai/test_context.py`

**Interfaces:**
- Consumes: `summarize_form`, `summarize_h2h`, `rest_days`, `data_quality`.
- Produces: `ContextData`; `load_context_data(baseline_path, data_dir, loader=None) -> ContextData`; `build_dossiers(data: ContextData, settings: AISettings) -> list[dict]`.

- [ ] **Step 1: Write the failing dossier test**

```python
def test_build_dossiers_keeps_quiniela_order_and_baseline(context_data):
    dossiers = build_dossiers(context_data, settings)
    assert [d["match_id"] for d in dossiers] == ["q1", "q2"]
    assert dossiers[0]["baseline"]["probabilities"] == {"1": 48.2, "X": 27.1, "2": 24.7}
    assert dossiers[0]["data_quality"]["score"] >= 0.4

def test_build_dossiers_rejects_duplicate_numbers(context_data):
    context_data.quiniela.append(dict(context_data.quiniela[0]))
    with pytest.raises(ValueError, match="duplicado"):
        build_dossiers(context_data, settings)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_context.py -v`
Expected: FAIL with `ImportError`/`AttributeError`.

- [ ] **Step 3: Implement `ContextData` and `load_context_data`**

`ContextData` agrupa `baseline`, `quiniela`, `standings`, `historical_matches`, `news`, `global_matches` y `odds` opcional. `load_context_data` lee el baseline por defecto de `app/api/predictions.json` y las colecciones con un `loader` inyectable; por defecto intenta Mongo y cae a `data/raw/<name>.json` o `data/<name>.json`. Si el baseline no existe, lanza `FileNotFoundError` con el mensaje `ejecuta python main.py analyze primero`.

- [ ] **Step 4: Implement `build_dossiers`**

Por cada entrada del baseline: localiza su `quiniela_match_number` en `quiniela`, valida duplicados, construye `match_id="q<N>"`, determina liga por pertenencia a standings, calcula forma global y local, H2H, descanso, importancia (`calculate_match_context`), noticias/bajas, cuotas/Losilla y `data_quality`. Convierte las probabilidades del baseline de `home/draw/away` a `1/X/2` (el resto de la capa IA usa `1/X/2`). Las bajas de noticias llevan `rating: null` y `confidence: "low"`; no se reutilizan los ratings fabricados `7.5`/`8.0`. Devuelve la lista ordenada por número. No incluye partidos posteriores a la fecha del partido.

- [ ] **Step 4b: Add the missing-baseline test**

```python
def test_load_context_data_reports_missing_baseline(tmp_path):
    with pytest.raises(FileNotFoundError, match="python main.py analyze"):
        load_context_data(tmp_path / "missing.json", tmp_path, loader=lambda name: [])
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_ai/test_context.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/ai/context.py tests/test_ai/test_context.py
git commit -m "feat(ai): build per-match dossiers from baseline and collected data"
```

---

### Task 6: Prompts y ejecución de los 15 analistas

**Files:**
- Create: `src/ai/prompts.py`
- Create: `src/ai/analyst.py`
- Test: `tests/test_ai/test_analyst.py`

**Interfaces:**
- Consumes: dossier `dict`, `LLMClient`, `AISettings`, `AnalysisResult`, `AnalysisOutcome`.
- Produces: `build_analysis_messages(dossier: dict) -> list[dict[str, str]]`; `run_analyses(dossiers, client, settings) -> list[AnalysisOutcome]`.

- [ ] **Step 1: Write the failing prompt test**

```python
def test_analysis_prompt_contains_constraints_and_dossier(dossier):
    messages = build_analysis_messages(dossier)
    system = messages[0]["content"]
    assert "no inventes" in system.lower()
    assert "±6" in system or "6.0" in system
    assert dossier["match_id"] in messages[1]["content"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_analyst.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `build_analysis_messages`**

System prompt en español con rol, reglas (no inventar, partir del baseline, ajuste máximo ±6, suma cero, JSON solo) y schema. User prompt con el dossier serializado y delimitado entre `<dossier>` y `</dossier>`.

- [ ] **Step 4: Write the failing analyst tests**

```python
def test_run_analyses_preserves_order_and_validates(dossiers, fake_client, settings):
    outcomes = run_analyses(dossiers, fake_client, settings)
    assert [o.match_id for o in outcomes] == [d["match_id"] for d in dossiers]
    assert all(o.result is not None for o in outcomes)

def test_run_analyses_marks_invalid_json_as_error(dossiers, bad_client, settings):
    outcomes = run_analyses(dossiers, bad_client, settings)
    assert outcomes[0].result is None
    assert "invalid" in outcomes[0].error.lower()

def test_run_analyses_respects_concurrency(dossiers, tracking_client, settings):
    run_analyses(dossiers, tracking_client, settings)
    assert tracking_client.max_concurrent <= settings.concurrency
```

- [ ] **Step 5: Implement `run_analyses`**

Usa `ThreadPoolExecutor(max_workers=settings.concurrency)`. Para cada dossier llama `client.chat_json`, valida con `AnalysisResult.model_validate`, comprueba que `result.match_id == dossier["match_id"]` y devuelve `AnalysisOutcome`. Si falla, `result=None` y `error` con el motivo. Mide `latency_ms`.

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/test_ai/test_analyst.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/ai/prompts.py src/ai/analyst.py tests/test_ai/test_analyst.py
git commit -m "feat(ai): run 15 concurrent match analysts with bounded output"
```

---

### Task 7: Ronda de contraste

**Files:**
- Create: `src/ai/debate.py`
- Test: `tests/test_ai/test_debate.py`

**Interfaces:**
- Consumes: `AnalysisOutcome`, `LLMClient`, `AISettings`, `build_analysis_messages`-style schema.
- Produces: `build_digest(outcomes) -> list[dict]`; `run_debate(dossiers, outcomes, client, settings) -> list[AnalysisOutcome]`.

- [ ] **Step 1: Write the failing digest test**

```python
def test_digest_is_short_and_has_no_dossiers(outcomes):
    digest = build_digest(outcomes)
    assert len(digest) == len(outcomes)
    assert "baseline" not in digest[0]
    assert len(digest[0]["reasoning"]) <= 200
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_debate.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `build_digest`**

Incluye `match_id`, `recommended_sign`, `confidence`, `adjustments` y `reasoning` recortado a 200 caracteres. No incluye dossiers ni transcripts.

- [ ] **Step 4: Write the failing debate tests**

```python
def test_debate_marks_revised_and_updates_result(dossiers, outcomes, revising_client, settings):
    revised = run_debate(dossiers, outcomes, revising_client, settings)
    assert revised[0].result.revised is True
    assert revised[0].result.recommended_sign == "X"

def test_debate_failure_keeps_original(dossiers, outcomes, bad_client, settings):
    revised = run_debate(dossiers, outcomes, bad_client, settings)
    assert revised[0].result == outcomes[0].result

def test_debate_disabled_makes_no_calls(dossiers, outcomes, tracking_client, settings_no_debate):
    run_debate(dossiers, outcomes, tracking_client, settings_no_debate)
    assert tracking_client.calls == 0
```

- [ ] **Step 5: Implement `run_debate`**

Si `settings.debate_rounds == 0`, devuelve `outcomes` sin cambios. Si no, construye el digest y llama una vez por outcome exitoso con un prompt que pide revisar manteniendo independencia. Valida el resultado; si falla, conserva el original. Marca `revised=True` cuando el JSON lo indique o cuando cambie el signo/ajustes.

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/test_ai/test_debate.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/ai/debate.py tests/test_ai/test_debate.py
git commit -m "feat(ai): add one bounded cross-analysis debate round"
```

---

### Task 8: Agregador determinista

**Files:**
- Create: `src/ai/aggregator.py`
- Test: `tests/test_ai/test_aggregator.py`

**Interfaces:**
- Consumes: baseline `dict`, `AnalysisOutcome`, `data_quality` `dict`, `AISettings`.
- Produces: `aggregate(baseline, outcome, quality, settings) -> FinalPrediction`.

- [ ] **Step 1: Write the failing aggregation tests**

```python
def test_aggregate_applies_weight_and_normalizes(baseline, outcome, quality, settings):
    final = aggregate(baseline, outcome, quality, settings)
    assert sum(final.probabilities.values()) == pytest.approx(100.0)
    assert final.prediction in {"1", "X", "2"}
    assert final.ai_status == "applied"

def test_aggregate_clamps_and_centers(baseline, extreme_outcome, quality, settings):
    final = aggregate(baseline, extreme_outcome, quality, settings)
    assert max(abs(v) for v in final.adjustment_applied.values()) <= settings.adjustment_limit + 1e-9
    assert sum(final.adjustment_applied.values()) == pytest.approx(0.0, abs=1e-9)

def test_aggregate_shrinks_when_debate_changed_sign(baseline, outcome, changed_sign_outcome, quality, settings):
    normal = aggregate(baseline, outcome, quality, settings)
    changed = aggregate(baseline, changed_sign_outcome, quality, settings)
    assert abs(changed.probabilities["1"] - baseline["probabilities"]["1"]) < \
           abs(normal.probabilities["1"] - baseline["probabilities"]["1"])

def test_aggregate_skips_low_quality(baseline, outcome, low_quality, settings):
    final = aggregate(baseline, outcome, low_quality, settings)
    assert final.ai_status == "skipped"
    assert final.probabilities == baseline["probabilities"]

def test_aggregate_falls_back_on_failed_outcome(baseline, failed_outcome, quality, settings):
    final = aggregate(baseline, failed_outcome, quality, settings)
    assert final.ai_status == "failed"
    assert final.probabilities == baseline["probabilities"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_aggregator.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `aggregate`**

Algoritmo exacto y orden de precedencia:

1. Clamp de cada ajuste a `±adjustment_limit`; restar la media para suma cero. Si tras centrar `max(abs(adj)) > limit`, escalar todo el vector por `limit / max(abs(adj))`. Esto garantiza `|adj_i| <= limit` y `sum(adj)=0` a la vez.
2. `weight = settings.weight * quality["score"]`; si `outcome.sign_changed`, `weight *= 0.6`.
3. `delta = weight * adj`; clamp a `±max_deviation`; centrar; si `max(abs(delta)) > max_deviation`, escalar por `max_deviation / max(abs(delta))`.
4. `final = normalize(baseline + delta)`; aplicar floor `1.0` y renormalizar.
5. Si el floor/renormalize deja alguna desviación por encima de `max_deviation + 0.01`, reducir `delta` un 1% y repetir hasta 3 veces.

Si `quality["score"] < min_data_quality`, `skipped`. Si `outcome.result is None`, `failed`. Devuelve `FinalPrediction` con `adjustment_applied` (el vector proyectado), `flags` (`dudoso` si el máximo final < 45) y `ai_status`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ai/test_aggregator.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ai/aggregator.py tests/test_ai/test_aggregator.py
git commit -m "feat(ai): aggregate analyst adjustments deterministically"
```

---

### Task 9: Informe y escritura de salidas

**Files:**
- Create: `src/ai/report.py`
- Test: `tests/test_ai/test_report.py`

**Interfaces:**
- Consumes: `FinalPrediction`, `AnalysisOutcome`, dossiers, settings, tiempos.
- Produces: `build_match_record(dossier, outcome, final) -> dict`; `build_report(...) -> dict`; `write_outputs(records, report, app_api_dir, processed_dir) -> tuple[Path, Path, Path]`.

- [ ] **Step 1: Write the failing report test**

```python
def test_report_counts_statuses_and_discrepancies(finals, outcomes, dossiers, settings):
    report = build_report(45, settings, outcomes, finals, dossiers, elapsed_seconds=12.5)
    assert report["matches_total"] == len(finals)
    assert report["applied"] + report["skipped"] + report["failed"] == len(finals)
    assert report["model"] == settings.model
    assert "discrepancies" in report
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_report.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `build_report`**

Incluye `generated_at` UTC ISO, `jornada`, `model`, `base_url`, settings no secretos, contadores, `discrepancies` (baseline vs final cuando cambia el signo), `dudosos`, `warnings`, `timings` y `matches` con el detalle por partido.

- [ ] **Step 4: Write the failing write test**

```python
def test_write_outputs_does_not_overwrite_baseline(tmp_path, records, report):
    app_api = tmp_path / "app" / "api"
    processed = tmp_path / "data" / "processed"
    app_api.mkdir(parents=True)
    baseline = app_api / "predictions.json"
    baseline.write_text('{"keep": true}', encoding="utf-8")

    paths = write_outputs(records, report, app_api, processed)

    assert baseline.read_text(encoding="utf-8") == '{"keep": true}'
    assert paths[0].name == "predictions_ai.json"
    assert paths[1].name == "upcoming_match_predictions_ai.json"
    assert paths[2].name == "ai_jornada_report.json"
    assert json.loads(paths[0].read_text(encoding="utf-8"))
```

- [ ] **Step 5: Implement `build_match_record` and `write_outputs`**

`build_match_record` combina `match_info`, `baseline`, `ai_analysis` (o `null`), `debate` (o `null`), `final_probabilities`, `final_prediction`, `data_quality`, `flags` y `ai_status`. `write_outputs` escribe UTF-8 con `ensure_ascii=False, indent=2`, crea los directorios y devuelve las tres rutas. Nunca toca `predictions.json`.

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/test_ai/test_report.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/ai/report.py tests/test_ai/test_report.py
git commit -m "feat(ai): write jornada report and AI predictions"
```

---

### Task 10: Pipeline y comando CLI

**Files:**
- Create: `src/ai/pipeline.py`
- Test: `tests/test_ai/test_pipeline.py`
- Modify: `main.py` (subparser `analyze-ai`)

**Interfaces:**
- Consumes: `load_context_data`, `build_dossiers`, `run_analyses`, `run_debate`, `aggregate`, `build_report`, `build_match_record`, `write_outputs`.
- Produces: `run_pipeline(baseline_path, app_api_dir, processed_dir, settings, client=None, limit=None, dry_run=False) -> dict`; `main(argv=None) -> int`.

- [ ] **Step 1: Write the failing dry-run test**

```python
def test_dry_run_builds_dossiers_without_client(tmp_path, monkeypatch, settings):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)
    result = pipeline.run_pipeline(
        tmp_path / "baseline.json",
        tmp_path / "app" / "api",
        tmp_path / "data" / "processed",
        settings, dry_run=True, limit=2,
    )
    assert result["dry_run"] is True
    assert len(result["dossiers"]) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_pipeline.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `run_pipeline`**

Carga datos, construye dossiers, aplica `limit`, y si `dry_run` devuelve los dossiers sin llamar al modelo. Si no, crea `LLMClient` si no se inyecta, ejecuta análisis y debate, agrega, construye `records` con `build_match_record`, construye el informe y escribe en `app_api_dir` y `processed_dir`. Si `len(dossiers) != 15`, añade un warning `solo N de 15 partidos`; no aborta. Si `settings.enabled` es falso o `settings.model` está vacío, lanza `ValueError`. Si el cliente lanza `LLMError`, propaga y no escribe archivos.

- [ ] **Step 4: Write the failing end-to-end and incomplete-jornada tests**

```python
def test_pipeline_end_to_end_with_fake_client(tmp_path, monkeypatch, context_data, fake_client, settings):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)
    result = pipeline.run_pipeline(
        tmp_path / "baseline.json",
        tmp_path / "app" / "api",
        tmp_path / "data" / "processed",
        settings, client=fake_client, limit=2,
    )
    assert (tmp_path / "app" / "api" / "predictions_ai.json").exists()
    assert (tmp_path / "data" / "processed" / "upcoming_match_predictions_ai.json").exists()
    assert (tmp_path / "data" / "processed" / "ai_jornada_report.json").exists()
    assert result["report"]["matches_total"] == 2

def test_pipeline_warns_when_jornada_is_incomplete(tmp_path, monkeypatch, context_data, fake_client, settings):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)
    result = pipeline.run_pipeline(
        tmp_path / "baseline.json", tmp_path / "app" / "api",
        tmp_path / "data" / "processed", settings, client=fake_client,
    )
    assert any("15" in w for w in result["report"]["warnings"])
```

- [ ] **Step 5: Implement `main` and wire `main.py`**

`main(argv)` parsea `--baseline`, `--app-api-dir`, `--processed-dir`, `--jornada`, `--model`, `--no-debate`, `--concurrency`, `--limit`, `--dry-run`. Usa `dataclasses.replace` para overrides. En `main.py`, añade `analyze-ai` y llama `pipeline.main(sys.argv[2:])`.

- [ ] **Step 6: Run tests and CLI smoke test**

Run: `pytest tests/test_ai/test_pipeline.py -v`
Expected: PASS.

Run: `python main.py analyze-ai --dry-run --limit 1`
Expected: construye 1 dossier y termina sin llamar al modelo. Si no hay baseline, muestra el mensaje que pide `python main.py analyze`.

- [ ] **Step 7: Commit**

```bash
git add src/ai/pipeline.py tests/test_ai/test_pipeline.py main.py
git commit -m "feat(ai): add analyze-ai pipeline and CLI command"
```

---

### Task 11: Métricas de backtest y standings as-of

**Files:**
- Create: `src/ai/backtest.py`
- Test: `tests/test_ai/test_backtest.py`
- Create: `scripts/backtest_ai.py`

**Interfaces:**
- Consumes: listas de probabilidades y resultados; partidos raw.
- Produces: `compute_metrics(probabilities, results) -> BacktestMetrics`; `build_standings_as_of(matches, as_of) -> list[dict]`; `walk_forward_baseline(matches, min_history=20) -> list[dict]`.

**Nota de alcance:** el histórico local es de ~5 semanas (51 La Liga + 55 Segunda). Este backtest es un **indicador**, no una prueba estadística. La validación principal es shadow mode: guardar las predicciones de la jornada y compararlas con los resultados reales. Las noticias no tienen fecha fiable, así que se excluyen del dossier de backtest.

- [ ] **Step 1: Write the failing metrics test**

```python
def test_compute_metrics_known_values():
    probs = [{"1": 60, "X": 25, "2": 15}, {"1": 20, "X": 30, "2": 50}]
    metrics = compute_metrics(probs, ["1", "2"])
    assert metrics.accuracy == 1.0
    assert metrics.log_loss == pytest.approx(-(math.log(0.6) + math.log(0.5)) / 2)
    assert metrics.brier == pytest.approx(((0.4**2 + 0.25**2 + 0.15**2) + (0.2**2 + 0.3**2 + 0.5**2)) / 2)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ai/test_backtest.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `compute_metrics`**

Convierte porcentajes a `[0,1]`, calcula accuracy, log-loss con clip `1e-15` y Brier multiclase. Devuelve `BacktestMetrics(n, accuracy, log_loss, brier)`.

- [ ] **Step 4: Write the failing standings test**

```python
def test_build_standings_as_of_excludes_future_matches(matches_raw):
    standings = build_standings_as_of(matches_raw, datetime(2026, 3, 1))
    assert all(row["matches_played"] >= 1 for row in standings)
    assert standings[0]["position"] == 1
```

- [ ] **Step 5: Implement `build_standings_as_of`**

Filtra partidos con scores y `date < as_of`; acumula puntos, jugados, ganados, empatados, perdidos, goles a favor/en contra; ordena por puntos, diferencia de goles y goles a favor.

- [ ] **Step 6: Implement `walk_forward_baseline`**

Ordena los partidos por fecha. Para cada partido con al menos `min_history` anteriores, construye `Match` objects solo con partidos previos usando `match_from_raw(..., status=MatchStatus.FINISHED)`, reconstruye standings as-of y ejecuta `PredictionEngine.predict`. Devuelve `[{"date", "home", "away", "probs", "result"}]`. No usa cuotas/Losilla históricas ni noticias. El informe debe declarar `n` y advertir si `n < 50`.

- [ ] **Step 7: Add `scripts/backtest_ai.py`**

CLI que carga `la_liga_all_matches` y `segunda_all_matches`, ejecuta `walk_forward_baseline` y imprime `n`, accuracy, log-loss y Brier. No llama al LLM por defecto; deja preparado un flag `--with-ai` para una fase posterior.

- [ ] **Step 8: Run tests and script smoke test**

Run: `pytest tests/test_ai/test_backtest.py -v`
Expected: PASS.

Run: `python scripts/backtest_ai.py --help`
Expected: muestra ayuda y termina con exit 0.

- [ ] **Step 9: Commit**

```bash
git add src/ai/backtest.py tests/test_ai/test_backtest.py scripts/backtest_ai.py
git commit -m "feat(ai): add backtest metrics and as-of standings"
```

---

### Task 12: Documentación y entorno

**Files:**
- Create: `.env.example`
- Modify: `README.md`
- Modify: `requirements.txt`

- [ ] **Step 1: Add AI variables to `.env.example`**

Incluye las claves del spec con valores seguros y un comentario de que `LLM_MODEL` debe rellenarse tras instalar Ollama.

- [ ] **Step 2: Add README section**

Sección “Capa de analistas IA local” con: instalación de Ollama, `ollama pull`, variables, `python main.py analyze` (genera el baseline de la app), `python main.py analyze-ai`, salidas, límites y que la IA no sustituye al motor. Incluye una nota del fix de `status` y de que los números de la app cambian respecto a versiones anteriores.

- [ ] **Step 3: Add explicit dependencies**

Añade `httpx>=0.28` y `pydantic>=2.0` a `requirements.txt` (aunque ya vengan de FastAPI).

- [ ] **Step 4: Run full AI test suite**

Run: `pytest tests/test_ai -q`
Expected: todos los tests pasan, ninguno hace red real.

- [ ] **Step 5: Commit**

```bash
git add .env.example README.md requirements.txt
git commit -m "docs(ai): document local analyst layer setup and usage"
```

---

### Task 13: Prueba de encaje del modelo (manual)

**Files:**
- Create: `docs/ai-benchmark.md` (notas de la prueba)

- [ ] **Step 1: Install Ollama and pull a candidate model**

Ejecuta el instalador de Ollama para Windows y `ollama pull <modelo>` (empezar por un 8B Q4 si hay dudas de VRAM; probar después 12B/14B Q4_K_M).

- [ ] **Step 2: Configure server context and parallelism**

Configura `OLLAMA_CONTEXT_LENGTH=4096`, `OLLAMA_NUM_PARALLEL=3`, `OLLAMA_MAX_LOADED_MODELS=1` y reinicia el servicio.

- [ ] **Step 3: Run a 3-match real analysis**

Run: `python main.py analyze` (si el baseline de la app no está actualizado) y después `python main.py analyze-ai --limit 3`.
Expected: 3 análisis válidos, ajustes dentro de límites, tres archivos de salida (`app/api/predictions_ai.json`, copia en `data/processed/` y el informe).

- [ ] **Step 4: Measure VRAM and latency**

Registra en `docs/ai-benchmark.md`: modelo, VRAM pico (`nvidia-smi`), tokens/s, tiempo total, validez del JSON y calidad cualitativa de 3 razonamientos.

- [ ] **Step 5: Decide model and concurrency**

Si hay OOM o latencia > 15 min, baja a 8B o `LLM_CONCURRENCY=2`. Si sobra VRAM y la calidad mejora, prueba 4. Documenta la decisión.

- [ ] **Step 6: Commit**

```bash
git add docs/ai-benchmark.md
git commit -m "docs(ai): record local model fit benchmark"
```

---

## Self-Review

- **Spec coverage:** fix de `status` (Task 0), settings (1), client (2), baseline de la app (3), signals (4), dossiers (5), analysts (6), debate (7), aggregation (8), report (9), CLI (10), backtest/shadow mode (11), docs (12), model fit (13). La integración visual (Fase 4) queda fuera de este plan, como dice el spec.
- **Step scan:** cada paso tiene una acción y una comprobación; los cuerpos de algoritmo solo aparecen donde la firma no basta (agregador, métricas, standings).
- **Type consistency:** `AnalysisOutcome.result` es `AnalysisResult | None`; `FinalPrediction.probabilities` usa claves `"1"|"X"|"2"`; `aggregate` consume `quality["score"]`; `build_report` consume los mismos `FinalPrediction`; `write_outputs` devuelve tres rutas.
- **Review Focus:** los nueve casos tienen test en las tareas indicadas.
- **Hallazgos del revisor resueltos:** baseline de la app (decisión A1), fix de `status` (decisión B1), debate aplica el revisado con shrink, agregador con proyección que garantiza límites, ratings de bajas a `null`, backtest como indicador y shadow mode como validación principal.
- **Proportion:** el plan define interfaces y tests; no transcribe la implementación completa.
