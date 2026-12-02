# AI Home Bias Contrast Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hacer que cada analista contraste explícitamente el sesgo local del baseline con el rendimiento del visitante fuera, separando evidencia del dossier de conocimiento general del modelo.

**Architecture:** Se enriquece el dossier con splits casa/fuera y un bloque determinista `home_bias_check`; se amplía `AnalysisResult` con campos auditables; se actualizan los prompts de análisis y debate; y los campos viajan a los registros y al informe. El agregador y el baseline de la app no se tocan.

**Tech Stack:** Python 3.10+, Pydantic v2, pytest, paquete existente `src/ai`.

**Spec:** `docs/superpowers/specs/2026-12-02-ai-home-bias-contrast-design.md`

## Global Constraints

- No modificar `app/api/predictions.json` ni el baseline de la app.
- No cambiar el agregador, `AI_ADJUSTMENT_LIMIT`, `AI_MAX_DEVIATION` ni el peso.
- `AnalysisResult` mantiene `extra="forbid"`; los campos nuevos son opcionales con defaults para no romper payloads antiguos.
- `prior_knowledge` solo se permite cuando la muestra del split es pequeña; se marca como conocimiento general, nunca como dato.
- Los tests no usan red; la comprobación contra el modelo real es manual.
- Mantener los prompts y las claves en español, siguiendo el código existente.

## Review Focus

- Un baseline que favorece al local con un visitante fuerte fuera debe dar `risk="high"` solo si la ventaja local es `<= 10`; por encima debe ser `medium`.
- Una muestra corta (`< 5` partidos) debe marcar `sample_ok=false` y permitir `prior_knowledge`; una muestra suficiente no debe justificar un prior.
- Payloads antiguos del modelo sin los campos nuevos deben seguir validando con los defaults.
- `home_bias_assessment="suspected"` sin `baseline_challenge`, y `used_prior=true` sin `prior_knowledge`, deben fallar solo ese partido, no abortar la jornada.
- El informe debe conservar `home_bias_check` y los campos de auditoría del análisis original, y avisar si se usa prior con muestra suficiente.

---

### Task 1: Splits de venue y `home_bias_check` en el dossier

**Files:**
- Modify: `src/ai/context.py`
- Test: `tests/test_ai/test_context.py`

**Interfaces:**
- Consumes: `ContextData`, `summarize_form`, `build_dossiers`.
- Produces: `home_bias_check(baseline: dict, home_venue_form: dict, away_venue_form: dict) -> dict` con las claves `baseline_home_favored`, `baseline_home_gap`, `home_ppp`, `away_ppp`, `venue_edge`, `home_sample`, `away_sample`, `sample_ok`, `risk` y `reason`.
- `_team_info` añade `venue_points_per_match` y `venue_matches_analyzed`.
- Cada dossier producido por `build_dossiers` incluye `home_bias_check`.

- [ ] **Step 1: Write the failing tests**

En `tests/test_ai/test_context.py`, añadir `home_bias_check` al import existente de `src.ai.context` y añadir:

```python
def test_home_bias_check_flags_home_favorite_against_strong_visitor():
    check = home_bias_check(
        {"probabilities": {"1": 40.0, "X": 32.0, "2": 28.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "high"
    assert check["baseline_home_gap"] == pytest.approx(8.0)
    assert check["venue_edge"] == pytest.approx(-1.0)
    assert check["sample_ok"] is True


def test_home_bias_check_medium_when_home_gap_is_large():
    check = home_bias_check(
        {"probabilities": {"1": 50.0, "X": 25.0, "2": 25.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "medium"


def test_home_bias_check_low_when_baseline_does_not_favor_home():
    check = home_bias_check(
        {"probabilities": {"1": 30.0, "X": 40.0, "2": 30.0}},
        {"points_per_match": 1.0, "matches_analyzed": 5},
        {"points_per_match": 2.0, "matches_analyzed": 5},
    )

    assert check["risk"] == "low"


def test_home_bias_check_marks_short_samples():
    check = home_bias_check(
        {"probabilities": {"1": 40.0, "X": 32.0, "2": 28.0}},
        {"points_per_match": 1.0, "matches_analyzed": 3},
        {"points_per_match": 2.0, "matches_analyzed": 4},
    )

    assert check["sample_ok"] is False


def test_build_dossiers_includes_home_bias_check(context_data, settings):
    dossier = build_dossiers(context_data, settings)[0]

    check = dossier["home_bias_check"]
    assert {
        "baseline_home_favored",
        "venue_edge",
        "risk",
        "sample_ok",
    } <= set(check)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_ai/test_context.py -v`

Expected: FAIL with `NameError`/`ImportError` for `home_bias_check` and missing dossier key.

- [ ] **Step 3: Implement the venue metrics and the check**

En `src/ai/context.py`, implementar la función antes de `build_dossiers`:

```python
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

    home_favored = p1 >= px and p1 >= p2
    gap = p1 - max(px, p2)
    away_resistant = away_ppp >= home_ppp

    if home_favored and away_resistant and gap <= 10:
        risk = "high"
    elif home_favored and away_resistant:
        risk = "medium"
    else:
        risk = "low"

    sample_ok = min(home_sample, away_sample) >= 5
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
```

2. En `_team_info`, añadir al dict devuelto:

```python
"venue_points_per_match": venue_form["points_per_match"],
"venue_matches_analyzed": venue_form["matches_analyzed"],
```

3. En `build_dossiers`, después de construir `baseline` y antes de `dossiers.append`, añadir al dict:

```python
"home_bias_check": home_bias_check(
    baseline, home_venue_form, away_venue_form
),
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_ai/test_context.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ai/context.py tests/test_ai/test_context.py
git commit -m "feat(ai): add venue splits and home-bias check to dossiers"
```

---

### Task 2: Campos auditables en `AnalysisResult`

**Files:**
- Modify: `src/ai/schemas.py`
- Test: `tests/test_ai/test_schemas.py`

**Interfaces:**
- Consumes: `AnalysisResult` existente.
- Produces: campos `home_bias_assessment`, `baseline_challenge`, `data_evidence`, `prior_knowledge`, `used_prior` con validación de coherencia.

- [ ] **Step 1: Write the failing tests**

Añadir a `tests/test_ai/test_schemas.py` (usar `pytest` y `ValidationError` de Pydantic si no están importados):

```python
def test_analysis_result_accepts_home_bias_audit_fields():
    result = AnalysisResult(
        match_id="q1",
        recommended_sign="1",
        confidence=60,
        adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
        reasoning="ok",
        home_bias_assessment="suspected",
        baseline_challenge="El visitante rinde mejor fuera.",
        data_evidence=["away_ppp 2.0"],
        prior_knowledge=["Elche compite bien fuera"],
        used_prior=True,
    )

    assert result.home_bias_assessment == "suspected"
    assert result.used_prior is True


def test_analysis_result_requires_challenge_when_bias_suspected():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
            home_bias_assessment="suspected",
            baseline_challenge="",
        )


def test_analysis_result_requires_prior_when_used_prior():
    with pytest.raises(ValidationError):
        AnalysisResult(
            match_id="q1",
            recommended_sign="1",
            confidence=60,
            adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
            reasoning="ok",
            used_prior=True,
            prior_knowledge=[],
        )


def test_analysis_result_defaults_new_audit_fields():
    result = AnalysisResult(
        match_id="q1",
        recommended_sign="1",
        confidence=60,
        adjustments={"1": 3.0, "X": -1.5, "2": -1.5},
        reasoning="ok",
    )

    assert result.home_bias_assessment == "not_applicable"
    assert result.baseline_challenge == ""
    assert result.data_evidence == []
    assert result.prior_knowledge == []
    assert result.used_prior is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_ai/test_schemas.py -v`

Expected: FAIL because the new fields/validators do not exist.

- [ ] **Step 3: Implement the fields and validators**

En `src/ai/schemas.py`, importar `model_validator`:

```python
from pydantic import BaseModel, ConfigDict, Field, model_validator
```

Añadir a `AnalysisResult` después de `revised`:

```python
home_bias_assessment: Literal[
    "justified", "suspected", "not_applicable"
] = "not_applicable"
baseline_challenge: str = Field(default="", max_length=500)
data_evidence: list[str] = Field(default_factory=list, max_length=5)
prior_knowledge: list[str] = Field(default_factory=list, max_length=3)
used_prior: bool = False

@model_validator(mode="after")
def _validate_home_bias_audit(self) -> "AnalysisResult":
    if (
        self.home_bias_assessment == "suspected"
        and not self.baseline_challenge.strip()
    ):
        raise ValueError(
            "baseline_challenge es obligatorio si "
            "home_bias_assessment='suspected'"
        )
    if self.used_prior and not self.prior_knowledge:
        raise ValueError(
            "prior_knowledge es obligatorio si used_prior=True"
        )
    return self
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_ai/test_schemas.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ai/schemas.py tests/test_ai/test_schemas.py
git commit -m "feat(ai): add auditable home-bias fields to analysis schema"
```

---

### Task 3: Reglas de contraste en los prompts de análisis y debate

**Files:**
- Modify: `src/ai/prompts.py`
- Modify: `src/ai/debate.py`
- Test: `tests/test_ai/test_analyst.py`
- Test: `tests/test_ai/test_debate.py`

**Interfaces:**
- Consumes: `home_bias_check` del dossier y los campos nuevos de `AnalysisResult`.
- Produces: system prompt con reglas de contraste y separación dato/prior; contexto de debate con `home_bias_check` y `baseline_challenge`.

- [ ] **Step 1: Write the failing tests**

En `tests/test_ai/test_analyst.py`, ampliar `test_analysis_prompt_contains_constraints_and_dossier`:

```python
assert "home_bias_check" in system
assert "baseline_challenge" in system
assert "prior_knowledge" in system
assert "used_prior" in system
assert "home_bias_assessment" in system
```

En `tests/test_ai/test_debate.py`, ampliar `test_debate_digest_excludes_own_match` para comprobar el contexto:

```python
assert "home_bias_check" in context
assert "baseline_challenge" in context
```

Añadir también a `tests/test_ai/test_analyst.py`:

```python
def test_run_analyses_degrades_invalid_home_bias_fields(dossiers, settings):
    class InvalidAuditClient:
        def chat_json(self, system, user):
            return {
                "match_id": dossiers[0]["match_id"],
                "recommended_sign": "1",
                "confidence": 60,
                "adjustments": {"1": 3.0, "X": -1.5, "2": -1.5},
                "reasoning": "ok",
                "home_bias_assessment": "suspected",
                "baseline_challenge": "",
            }

    outcomes = run_analyses(dossiers[:1], InvalidAuditClient(), settings)

    assert outcomes[0].result is None
    assert "baseline_challenge" in outcomes[0].error
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_ai/test_analyst.py tests/test_ai/test_debate.py -v`

Expected: FAIL because the prompts/context do not mention the new fields.

- [ ] **Step 3: Update the prompts and debate context**

En `src/ai/prompts.py`, añadir al system prompt:

```text
- Antes de ajustar, lee `home_bias_check` y compara `home_ppp` con `away_ppp`.
- Si `home_bias_check.risk` es "high" o "medium", rellena
  `baseline_challenge` con el mejor argumento del visitante y di si el
  baseline está justificado.
- Si `home_bias_check.sample_ok` es false, dilo explícitamente y no
  presentes el prior como dato.
- Separa `data_evidence` (solo dossier) de `prior_knowledge` (conocimiento
  general, confianza low/medium). Si usas prior, `used_prior` debe ser true
  y solo está permitido con muestra pequeña (<5 partidos).
- `recommended_sign` y `reasoning` deben ser coherentes: el razonamiento
  debe explicar el signo elegido, no solo los factores del partido.
```

Ampliar el schema de ejemplo con:

```json
"home_bias_assessment": "justified",
"baseline_challenge": "El visitante rinde mejor fuera, pero...",
"data_evidence": ["away_ppp 2.0"],
"prior_knowledge": ["Elche compite bien fuera"],
"used_prior": false
```

En `src/ai/debate.py`, dentro de `_build_debate_messages`, añadir al `context`:

```python
"home_bias_check": dossier.get("home_bias_check"),
"baseline_challenge": outcome.result.baseline_challenge,
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_ai/test_analyst.py tests/test_ai/test_debate.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ai/prompts.py src/ai/debate.py tests/test_ai/test_analyst.py tests/test_ai/test_debate.py
git commit -m "feat(ai): require explicit home-bias contrast in prompts"
```

---

### Task 4: Auditoría en registros e informe

**Files:**
- Modify: `src/ai/report.py`
- Test: `tests/test_ai/test_report.py`

**Interfaces:**
- Consumes: `dossier["home_bias_check"]` y los campos nuevos de `AnalysisResult`.
- Produces: `build_match_record` incluye `home_bias_check`, `home_bias_assessment`, `baseline_challenge`, `used_prior` y `prior_knowledge`; `build_report` añade `home_bias_risk`, `home_bias_assessment` y `used_prior` al resumen, y un warning si se usa prior con `sample_ok=true`.

- [ ] **Step 1: Write the failing tests**

Añadir a `tests/test_ai/test_report.py`:

```python
def test_record_includes_home_bias_audit(dossiers, outcomes, finals):
    dossier = {
        **dossiers[0],
        "home_bias_check": {"risk": "high", "sample_ok": False},
    }
    result = outcomes[0].result.model_copy(
        update={
            "home_bias_assessment": "suspected",
            "baseline_challenge": "El visitante rinde mejor fuera.",
            "used_prior": True,
            "prior_knowledge": ["Elche compite fuera"],
        }
    )
    outcome = AnalysisOutcome(match_id="q1", result=result)

    record = build_match_record(
        dossier, outcome, finals[0], original_outcome=outcome
    )

    assert record["home_bias_check"]["risk"] == "high"
    assert record["home_bias_assessment"] == "suspected"
    assert record["baseline_challenge"].startswith("El visitante")
    assert record["used_prior"] is True
    assert record["prior_knowledge"] == ["Elche compite fuera"]


def test_report_warns_prior_with_sufficient_sample(
    dossiers, outcomes, finals, settings
):
    dossier = {
        **dossiers[0],
        "home_bias_check": {"risk": "low", "sample_ok": True},
    }
    result = outcomes[0].result.model_copy(
        update={
            "used_prior": True,
            "prior_knowledge": ["Elche compite fuera"],
        }
    )
    outcome = AnalysisOutcome(match_id="q1", result=result)

    report = build_report(
        46,
        settings,
        [outcome],
        [finals[0]],
        [dossier],
        elapsed_seconds=1.0,
    )

    assert any("prior" in warning.lower() for warning in report["warnings"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_ai/test_report.py -v`

Expected: FAIL because the record/report do not include the new fields.

- [ ] **Step 3: Implement the audit fields and warning**

En `src/ai/report.py`:

1. En `build_match_record`, añadir al dict devuelto:

```python
"home_bias_check": dossier.get("home_bias_check"),
"home_bias_assessment": (
    original_result.home_bias_assessment if original_result else None
),
"baseline_challenge": (
    original_result.baseline_challenge if original_result else None
),
"used_prior": original_result.used_prior if original_result else None,
"prior_knowledge": (
    original_result.prior_knowledge if original_result else None
),
```

2. En `_match_summary`, añadir:

```python
"home_bias_risk": (dossier.get("home_bias_check") or {}).get("risk"),
"home_bias_assessment": original.home_bias_assessment if original else None,
"used_prior": original.used_prior if original else None,
```

3. En `build_report`, después de construir `originals_by_match`, añadir el warning:

```python
for dossier in dossiers:
    original = originals_by_match.get(dossier.get("match_id"))
    sample_ok = (
        dossier.get("home_bias_check") or {}
    ).get("sample_ok", False)
    if (
        dossier.get("match_id")
        and original is not None
        and original.result is not None
        and original.result.used_prior
        and sample_ok
    ):
        warnings.append(
            f"{dossier['match_id']}: prior_knowledge usado con muestra suficiente"
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_ai/test_report.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ai/report.py tests/test_ai/test_report.py
git commit -m "feat(ai): audit home-bias contrast in records and report"
```

---

### Task 5: Integración en el pipeline y comprobación con el modelo real

**Files:**
- Modify: `tests/test_ai/conftest.py`
- Modify: `tests/test_ai/test_pipeline.py`
- Modify: `README.md`
- Modify: `docs/ai-benchmark.md`

**Interfaces:**
- Consumes: todos los campos y dossiers de las tareas anteriores.
- Produces: payload fake con los campos nuevos; test end-to-end que comprueba `home_bias_check` en el record; documentación de la nueva lógica.

- [ ] **Step 1: Write the failing pipeline test**

Añadir a `tests/test_ai/test_pipeline.py`:

```python
def test_pipeline_record_includes_home_bias_audit(
    tmp_path, monkeypatch, context_data, fake_client, settings
):
    monkeypatch.setattr(pipeline, "load_context_data", lambda *a, **k: context_data)

    result = pipeline.run_pipeline(
        tmp_path / "baseline.json",
        tmp_path / "app" / "api",
        tmp_path / "data" / "processed",
        settings,
        client=fake_client,
        limit=1,
    )

    record = result["records"][0]
    assert "home_bias_check" in record
    assert record["home_bias_check"]["risk"] in {"low", "medium", "high"}
    assert record["home_bias_assessment"] == "justified"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ai/test_pipeline.py::test_pipeline_record_includes_home_bias_audit -v`

Expected: FAIL because the fake payload does not include `home_bias_assessment`.

- [ ] **Step 3: Update the fake payload and docs**

En `tests/test_ai/conftest.py`, añadir a `_analysis_payload`:

```python
"home_bias_assessment": "justified",
"baseline_challenge": "El baseline está justificado por la forma local.",
"data_evidence": ["forma local"],
"prior_knowledge": [],
"used_prior": False,
```

En `README.md`, añadir una frase a la sección de límites:

```text
- El analista contrasta el sesgo local con el split del visitante fuera
  (`home_bias_check`) y separa `data_evidence` de `prior_knowledge`.
```

En `docs/ai-benchmark.md`, añadir una sección corta:

```text
## Contraste de sesgo local

La prueba con `home_bias_check` debe revisar que, cuando el baseline favorece
al local y el visitante rinde mejor fuera, el informe incluya
`baseline_challenge` y `home_bias_assessment`. Si la muestra es <5, el modelo
puede usar `prior_knowledge`, siempre marcado como conocimiento general.
```

- [ ] **Step 4: Run the full suite**

Run: `python -m pytest -q`

Expected: all tests pass.

- [ ] **Step 5: Manual model check**

Guardar el baseline actual y restaurarlo al terminar, para no dejar tocado
`app/api/predictions.json`:

```bash
cp app/api/predictions.json "${TMP:-/tmp}/predictions.json.bak"
python main.py analyze
python main.py analyze-ai --limit 3 --jornada 46
mv "${TMP:-/tmp}/predictions.json.bak" app/api/predictions.json
```

Comprobar en `data/processed/ai_jornada_report.json` que cada partido incluye
`home_bias_check`, `home_bias_assessment` y, cuando aplique,
`baseline_challenge`/`used_prior`. Si la jornada no tiene un caso de riesgo
alto, revisar el bloque `home_bias_check` de los dossiers y usar los tests
sintéticos de la Task 1 para la lógica de `risk`.

- [ ] **Step 6: Commit**

```bash
git add tests/test_ai/conftest.py tests/test_ai/test_pipeline.py README.md docs/ai-benchmark.md
git commit -m "test(ai): cover home-bias contrast end to end"
```

---

## Self-Review

- **Spec coverage:** dossier `home_bias_check` (Task 1), schema auditable (Task 2), prompt/debate (Task 3), informe/registros (Task 4), pipeline/docs/modelo (Task 5). El agregador y el baseline quedan fuera por diseño.
- **Step scan:** cada paso tiene test, ejecución, implementación y commit; las firmas y valores del spec están fijados.
- **Type consistency:** `home_bias_check` devuelve las mismas claves que consumen prompt, registro e informe; `AnalysisResult` usa los mismos nombres en schema, prompt y report.
- **Review Focus:** los cinco casos límite tienen test en la tarea que posee el código.
- **Proportion:** el plan define interfaces y tests; no transcribe el cuerpo completo de los módulos.
