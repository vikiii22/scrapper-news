# Capa de analistas IA local para La Quiniela — Diseño

- **Fecha:** 2026-12-02
- **Rama:** `feat/AalistAI`
- **Estado:** aprobada (2026-12-02)
- **Alcance de esta fase:** capa de IA que **ajusta con límites** la predicción del motor determinista existente. No sustituye al motor, no entrena modelos y no añade datos nuevos de jugador.

---

## 1. Por qué

El motor actual (`PredictionEngine`) ya calcula probabilidades 1X2 con Poisson y varios factores (tabla, forma, H2H, cuotas, Losilla, bajas, descanso). Queremos una segunda opinión local, barata y reproducible que:

- Detecte matices que el motor pondera mal (contexto competitivo, bajas, rachas, calendario).
- Deje una justificación legible por partido y por jornada.
- No introduzca oscilaciones arbitrarias ni dependa de una API de pago.
- Se pueda evaluar contra el motor actual antes de confiar en ella.

La IA **no calcula el 1X2 final**. Propone un ajuste pequeño y acotado; un agregador determinista decide el resultado final.

## 2. Decisiones ya tomadas

1. **Enfoque A:** la IA es analista que ajusta el motor, no predictor independiente.
2. **Una rama aparte:** `feat/AalistAI`.
3. **Fase 1 sin datos nuevos de jugador.** Se usan tabla, forma del equipo, H2H, cuotas, Losilla, bajas/noticias y descanso. La forma individual por partido queda para una Fase 2 con su propio scraper.
4. **15 analistas, uno por partido**, más una ronda de contraste entre ellos y un agregador numérico.
5. **Modelo local configurable.** El diseño no queda atado a un modelo concreto.
6. **Baseline de referencia:** `app/api/predictions.json`, generado por `python main.py analyze` (`scripts/analyze_quiniela.py`). Es el archivo que consume la app. La capa IA lee ese baseline y escribe `app/api/predictions_ai.json`; no usa el `data/processed/upcoming_match_predictions.json` obsoleto.
7. **Bug de `status` corregido antes:** los partidos históricos se crearán con `MatchStatus.FINISHED` en un commit separado y con test. Sin eso, `_get_recent_team_metrics` descarta todo el histórico y el Poisson usa siempre `1.2`. Los números de la app cambiarán respecto a hoy; es intencionado.

## 3. Objetivos y no objetivos

### Objetivos

- Ejecutar 15 análisis independientes en paralelo lógico (con concurrencia física limitada por VRAM).
- Producir, por partido, un ajuste acotado y justificado sobre las probabilidades base.
- Producir un informe de jornada con consensos, discrepancias, riesgos y avisos de calidad de datos.
- Mantener intacto el pipeline actual y sus salidas (salvo el fix de `status`, que va en un commit separado y documentado).
- Poder comparar baseline vs baseline+IA con métricas objetivas.
- Fallar de forma segura: si el modelo no está disponible o devuelve algo inválido, se usa el baseline.

### No objetivos

- Entrenar o hacer fine-tuning de un modelo.
- Sustituir `PredictionEngine`.
- Analizar forma por jugador partido a partido (Fase 2).
- Dar consejos de apuestas, stake o gestión de bankroll.
- Predicción en vivo.
- Usar APIs cloud de LLM.

### Anti-objetivos (señales de que esto ha fallado)

- La IA cambia probabilidades sin límite o sin justificación verificable.
- El resultado no es reproducible (temperatura/seed no fijados, prompts cambiantes).
- Se afirma “más preciso” sin backtest ni comparación.
- Se rompe la app estática o el JSON de predicciones actual.

## 4. Restricciones

- **Hardware:** RTX 3060 12 GB, i5-11600K, 32 GB RAM, Windows.
- **VRAM:** un modelo 8B–14B en Q4 cabe, pero no 15 contextos concurrentes grandes. La concurrencia física será configurable (por defecto 3) y los 15 análisis se encolan.
- **Datos:** no hay histórico fiable de ratings/minutos/xG por jugador en el repo local. Las bajas pueden venir vacías porque el parser actual no siempre las rellena; además, `parse_players` inventa ratings `7.5`/`8.0`. El dossier usará `rating: null` y `confidence: "low"` para noticias no confirmadas, y declarará la calidad de cada señal.
- **Cuotas y bajas:** en la Fase 1 pueden estar ausentes (`has_odds=false`, `has_injuries=false`). El umbral `data_quality >= 0.4` se alcanza con forma de 5 partidos por equipo (0.5) y, si hay Losilla, 0.65. No se re-scrapea para rellenarlas.
- **Baseline:** la app lee `app/api/predictions.json`; `data/processed/upcoming_match_predictions.json` está obsoleto y `generate_predictions.py` no lo escribe. La fuente de verdad es el JSON de la app.
- **Entorno:** Ollama y llama.cpp no están instalados hoy. Habrá un paso de instalación y una prueba de encaje del modelo.
- **Sin red adicional:** el único tráfico nuevo es a `localhost`. Mongo y los scrapers existentes no cambian.
- **Reproducibilidad:** `temperature` baja, `seed` fija, modelo y versión registrados en la salida.

## 5. Arquitectura

```
scripts/analyze_quiniela.py  (baseline de la app, con factors y número)
        │
        ▼
app/api/predictions.json  (baseline, intacto)
        │
        ▼
src/ai/pipeline.py  ──►  src/ai/context.py  ──►  dossiers por partido
        │                       ▲
        │                       └── standings, histórico, noticias, Losilla
        ▼
src/ai/analyst.py  ──►  15 llamadas (cola con concurrencia N)  ──►  JSON validado
        │
        ▼
src/ai/debate.py   ──►  1 ronda de contraste (15 llamadas)     ──►  JSON validado
        │
        ▼
src/ai/aggregator.py  ──►  probabilidades finales deterministas
        │
        ▼
app/api/predictions_ai.json
data/processed/upcoming_match_predictions_ai.json
data/processed/ai_jornada_report.json
```

Módulos nuevos:

| Módulo | Responsabilidad |
|---|---|
| `src/ai/settings.py` | Configuración por entorno, defaults y validación. |
| `src/ai/client.py` | Cliente OpenAI-compatible para el servidor local; timeouts, reintentos, JSON mode. |
| `src/ai/context.py` | Carga datos, empareja partidos y construye el dossier por partido. |
| `src/ai/prompts.py` | System/user prompts versionados. |
| `src/ai/schemas.py` | Modelos Pydantic de entrada/salida y validación. |
| `src/ai/analyst.py` | Ejecuta los 15 análisis con concurrencia limitada. |
| `src/ai/debate.py` | Ronda de contraste y detección de cambios. |
| `src/ai/aggregator.py` | Clamping, suma cero, shrinkage, normalización y topes. |
| `src/ai/report.py` | Informe de jornada y metadatos. |
| `src/ai/pipeline.py` | Orquestación y CLI. |
| `src/ai/backtest.py` | Evaluación walk-forward baseline vs IA. |

## 6. Flujo de datos

0. **Prerrequisito (commit separado):** corregir la creación de partidos históricos para que usen `MatchStatus.FINISHED` en `analyze_quiniela.py` y `generate_predictions.py`. Añadir un test que demuestre que `_get_recent_team_metrics` cuenta partidos y no cae al fallback `1.2`. Sin este fix, todo lo demás se construye sobre un Poisson desactivado.
1. Cargar `app/api/predictions.json` (baseline ya generado por `python main.py analyze`). Debe contener los 15 partidos, su `quiniela_match_number`, `factors` y `predicted_score`. Si no existe o está incompleto, `analyze-ai` falla con un mensaje claro pidiendo ejecutar `python main.py analyze` primero.
2. Cargar `quiniela_matches` y las colecciones de enriquecimiento (`*_standings`, `*_all_matches`, `news_data`, `global_recent_matches`) con `load_mongo_data`, con fallback a JSON local.
3. Para cada entrada del baseline, localizar su partido de Quiniela por `quiniela_match_number` y usar sus nombres, fecha y liga. No se re-empareja por nombres ni se re-ejecuta `PredictionEngine`: el baseline y sus `factors` son la fuente de verdad.
4. Enriquecer con señales de equipo: posición/puntos, forma de los últimos 5, H2H, descanso, importancia, bajas/noticias, cuotas y Losilla cuando estén disponibles.
5. Serializar el dossier con el baseline y las señales, calculando `data_quality`.
6. Ejecutar los 15 analistas y la ronda de contraste.
7. Agregar de forma determinista y escribir las salidas.
8. Guardar metadatos: modelo, versión, parámetros, latencias, tokens, reintentos.

**Importante:** la capa IA no vuelve a scrapear ni a recalcular el motor. Consume lo que ya recolectó el pipeline. Si faltan datos, lo declara; no los inventa.

**Cambios necesarios en el baseline:** `analyze_quiniela.py` debe incluir `factors`, `predicted_score` y `quiniela_match_number` en cada entrada de `app/api/predictions.json`. Para el número, `QuinielaBet` debe llevar el `numero` del partido; el analizador ya lo conoce. Son cambios aditivos y compatibles con la app actual.

## 7. Contrato del dossier

Cada partido se envía al analista como un único JSON compacto. Campos mínimos:

```json
{
  "match_id": "q1",
  "quiniela_number": 1,
  "league": "La Liga",
  "date": "2026-02-13T21:00:00",
  "home_team": {
    "name": "Elche",
    "position": 9,
    "points": 30,
    "played": 24,
    "form_last_5": ["W", "D", "L", "W", "W"],
    "goals_for_avg_5": 1.4,
    "goals_against_avg_5": 1.1,
    "home_form_last_5": ["W", "W", "D", "L", "W"]
  },
  "away_team": { "...": "misma estructura" },
  "h2h": {
    "last_5": ["1", "X", "2", "1", "1"],
    "home_wins": 3,
    "draws": 1,
    "away_wins": 1
  },
  "rest_days": { "home": 6, "away": 3 },
  "importance": { "home": "media", "away": "alta", "tension": 2.4 },
  "injuries": {
    "home": [{ "name": "Jugador", "rating": null, "confidence": "low", "source": "news" }],
    "away": []
  },
  "news": {
    "player_issues": [{ "player": "Jugador", "context": "...", "source": "Marca" }],
    "logistic_issues": []
  },
  "odds": { "1": 1.45, "X": 4.20, "2": 6.50 },
  "losilla": { "jugados": { "1": 55.0, "X": 25.0, "2": 20.0 }, "probables": { "...": 0 } },
  "baseline": {
    "probabilities": { "1": 48.2, "X": 27.1, "2": 24.7 },
    "recommended": "1",
    "confidence": 48.2,
    "factors": { "standings": 0.4, "form": 0.2, "h2h": 0.1, "rest_days": 0.0, "importance": 0.1, "weather": 0.0, "total": 0.8 },
    "lambdas": { "home": 1.62, "away": 0.94 },
    "predicted_score": "1-0",
    "neutral_ground": false,
    "odds_used": true,
    "losilla_used": true
  },
  "data_quality": {
    "score": 0.85,
    "has_odds": true,
    "has_losilla": true,
    "has_injuries": false,
    "has_xg": false,
    "matches_home": 5,
    "matches_away": 5,
    "warnings": ["Sin datos de bajas fiables", "Sin xG del partido"]
  }
}
```

Reglas:

- `data_quality.score` en `[0, 1]`; se calcula con señales presentes y número de partidos analizados.
- Si `score < 0.4`, el partido se marca `skip_ai` y se usa el baseline tal cual.
- No se incluye ninguna información posterior a la fecha del partido. Para producción todas las fuentes son previas; para backtest se filtra por `date < match.date`.
- Los nombres de equipos y jugadores se tratan como datos, nunca como instrucciones.

## 8. Contrato del analista

Salida esperada (JSON estricto, validado con Pydantic):

```json
{
  "match_id": "q1",
  "recommended_sign": "1",
  "confidence": 62,
  "adjustments": { "1": 3.0, "X": -1.5, "2": -1.5 },
  "reasoning": "El local llega mejor y el visitante acumula bajas en defensa; el mercado ya lo descuenta.",
  "key_factors": ["forma local", "bajas visitante", "descanso"],
  "risks": ["el empate sigue infravalorado si el local no marca pronto"],
  "data_gaps": ["sin xG reciente"]
}
```

Reglas del prompt:

- No inventar datos; si falta algo, va a `data_gaps`.
- No recalcular desde cero: partir de `baseline.probabilities`.
- `adjustments` en puntos porcentuales, máximo `±AI_ADJUSTMENT_LIMIT` por signo (default 6.0) y suma ≈ 0.
- Si no hay evidencia suficiente, devolver ajustes 0.
- `reasoning` máximo 120 palabras; `key_factors` y `risks` máximo 5 elementos.
- Responder solo con JSON; sin markdown.

Validación y reintentos:

1. Parsear JSON. Si falla, reintentar una vez con un prompt de reparación que incluya el error.
2. Validar schema y rangos. Si falla, descartar el análisis de ese partido y usar ajuste 0.
3. Si el `match_id` no coincide, descartar.
4. Registrar el error y el raw response (truncado) para diagnóstico.

## 9. Ronda de contraste

Objetivo: que los 15 analistas “comenten entre ellos” sin disparar el coste ni crear conformidad artificial.

- Una sola ronda adicional, 15 llamadas.
- Cada analista recibe un **digest** de los otros 14: `match_id`, `recommended_sign`, `confidence`, `adjustments` y un `reasoning` recortado a ~40 palabras.
- No recibe los transcripts completos ni los dossiers de los demás.
- Se le pide mantener independencia: cambiar solo si hay un argumento concreto, y explicar el cambio.
- Salida: mismo schema, marcado con `revised: true/false`.
- **Qué se aplica:** si la revisión es válida, el agregador usa el **ajuste revisado**. Si el signo cambia respecto al original, reduce el peso del ajuste a `0.6 × weight` y lo reporta como discrepancia. Si solo cambia la magnitud, se aplica la nueva magnitud con el peso normal. El informe conserva siempre el original y el revisado.

Con 15 partidos distintos, el contraste sirve sobre todo para detectar sesgos de jornada (demasiados locales, exceso de confianza, empates ignorados), no para que un analista “convenza” a otro sobre su propio partido. Eso se refleja en el informe.

## 10. Agregación numérica

Todo el cálculo final es determinista y vive fuera del LLM.

```
# 1. Proyección del ajuste: garantiza |adj_i| <= limit y sum(adj) == 0
adj = clamp(analysis.adjustments, -limit, +limit)
adj = adj - mean(adj)
if max(abs(adj)) > limit:
    adj = adj * (limit / max(abs(adj)))

# 2. Peso y aplicación
weight = AI_WEIGHT * data_quality.score
if debate.sign_changed: weight *= 0.6
delta = weight * adj

# 3. Tope de desviación: garantiza |delta_i| <= max_deviation
delta = clamp(delta, -max_deviation, +max_deviation)
delta = delta - mean(delta)
if max(abs(delta)) > max_deviation:
    delta = delta * (max_deviation / max(abs(delta)))

# 4. Normalización y suelo
final = normalize(baseline.probabilities + delta)
final = floor_and_renormalize(final, 1.0)

# 5. Verificación final: si el floor/renormalize empuja alguna desviación
#    por encima de max_deviation + 0.01, se reduce delta un 1% y se repite
#    hasta 3 veces.
```

Precedencia explícita: primero se cumple `|adj_i| <= limit` y `sum(adj)=0`; después `|delta_i| <= max_deviation`; después el floor de `1.0` y la renormalización. Si el floor entra en conflicto con el tope, gana el floor y el tope se relaja como máximo `0.01`; el test lo verifica con tolerancia.

Defaults:

- `AI_WEIGHT = 0.7`
- `AI_ADJUSTMENT_LIMIT = 6.0`
- `AI_MAX_DEVIATION = 8.0`
- `AI_MIN_DATA_QUALITY = 0.4`

Notas:

- La `confidence` del LLM **no** se usa como probabilidad. Como mucho, se muestra en el informe y se usa para ordenar la revisión humana.
- No se aplica una corrección global automática por “sesgo de jornada”. Se reporta como aviso; si se quiere corregir, será una decisión posterior y validada.
- Si el baseline y la IA discrepan y la probabilidad máxima final queda por debajo de un umbral (p. ej. 45%), el partido se marca como `dudoso` y se sugiere doble en el informe. No se cambia el signo por ello.

## 11. Backtesting y validación

Sin esto, “más preciso” es una opinión.

- **Shadow mode como validación principal:** guardar las predicciones IA de la jornada actual y compararlas con los resultados reales cuando se jueguen. Es la validación más honesta y no requiere datos históricos de cuotas.
- `src/ai/backtest.py` puede recorrer los partidos históricos disponibles, pero el histórico local es de unas **5 semanas** (51 La Liga + 55 Segunda). Sirve como indicador, no como prueba estadística.
- Para cada partido, construye el contexto solo con partidos anteriores (`date < target.date`) y una clasificación reconstruida a esa fecha. Las noticias no tienen fecha fiable: en backtest se excluyen del dossier.
- Ejecuta baseline y baseline+IA con los mismos inputs disponibles. Donde no haya cuotas/Losilla históricas, se ejecutan ambos sin ellas para aislar el efecto de la IA.
- Métricas: accuracy 1X2, log-loss, Brier score y cobertura. La calibración por bins solo se reporta si hay muestra suficiente.
- Mínimo orientativo: 50 partidos con contexto suficiente. Si no se llega, el informe lo dice y no se sacan conclusiones.

Criterio de aceptación para “mejora”:

- En la misma muestra y con los mismos inputs, `log_loss(IA) <= log_loss(baseline)` y `brier(IA) <= brier(baseline)`.
- Sin empeoramiento de calibración en los bins con más muestra.
- Si no se cumple, o si la muestra es insuficiente, la capa IA se queda como explicación/segunda opinión, no como ajuste automático.

## 12. Modelo y runtime

- **Runtime por defecto:** Ollama en Windows, API OpenAI-compatible en `http://localhost:11434/v1`. Es la vía más simple con GPU y JSON mode.
- **Alternativa:** `llama-server` (llama.cpp) con CUDA. El cliente es compatible, así que se puede cambiar sin tocar el pipeline.
- **Modelo:** configurable. Objetivo inicial: un instruct de 8B–14B en Q4_K_M. Ejemplos a evaluar: Qwen 2.5/3 14B Instruct, Gemma 3 12B, Llama 3.x 8B. La elección final se hace con una prueba corta de calidad y velocidad, no por intuición.
- **Parámetros iniciales:** `temperature=0.2`, `top_p=0.9`, `seed=42`, `num_ctx=4096`, `max_tokens=800`.
- **Concurrencia:** 15 análisis lógicos, `LLM_CONCURRENCY=3` por defecto. Si hay OOM, bajar a 2 o usar un modelo 8B. Si sobra VRAM, subir a 4.
- **Tiempo esperado:** 5–12 minutos por jornada contando las dos rondas. Es un proceso batch, no interactivo.
- **Reproducibilidad:** fijar seed y registrar modelo, digest/versión y parámetros en la salida.

Prueba de encaje obligatoria antes de implementar la UI:

1. Instalar Ollama y descargar el modelo candidato.
2. Medir VRAM pico y tokens/s con `num_ctx=4096` y concurrencia 1, 2 y 3.
3. Ejecutar 3 dossiers reales y revisar si el JSON es válido y el razonamiento es útil.
4. Elegir modelo y concurrencia con esos datos.

## 13. Configuración

Variables de entorno (con defaults en `src/ai/settings.py`):

```env
AI_ENABLED=true
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=<modelo-elegido>
LLM_API_KEY=ollama
LLM_TIMEOUT_SECONDS=180
LLM_MAX_RETRIES=2
LLM_TEMPERATURE=0.2
LLM_MAX_TOKENS=800
LLM_CONCURRENCY=3
LLM_NUM_CTX=4096
AI_WEIGHT=0.7
AI_ADJUSTMENT_LIMIT=6.0
AI_MAX_DEVIATION=8.0
AI_MIN_DATA_QUALITY=0.4
AI_DEBATE_ROUNDS=1
AI_SEED=42
```

No se toca el `.env` actual con secretos. Se añade `.env.example` con estas claves vacías/seguras.

## 14. CLI y salidas

Comando nuevo:

```bash
python main.py analyze-ai
```

Flags:

- `--baseline <ruta>` (por defecto `app/api/predictions.json`)
- `--jornada N` (si no, se deduce de `quiniela_matches`)
- `--model <nombre>`
- `--no-debate`
- `--concurrency N`
- `--limit N` (para pruebas con 1–3 partidos)
- `--dry-run` (construye dossiers y estima tokens, sin llamar al modelo)
- `--output-dir <ruta>` (por defecto `app/api`)

Antes de ejecutar: `python main.py analyze` debe haber generado `app/api/predictions.json` con `factors`, `predicted_score` y `quiniela_match_number`.

Salidas:

1. `app/api/predictions_ai.json` (la que podrá consumir la app en la Fase 4)
   - Por partido: `match_info`, `baseline`, `ai_analysis`, `debate`, `final_probabilities`, `final_prediction`, `data_quality`, `flags`, `ai_status`.
2. `data/processed/upcoming_match_predictions_ai.json` (copia para análisis)
3. `data/processed/ai_jornada_report.json`
   - Metadatos del modelo y ejecución.
   - Resumen: consensos, discrepancias, partidos dudosos, avisos de calidad.
   - Tiempos y tokens por llamada.
4. Opcional: colecciones Mongo `upcoming_match_predictions_ai` y `ai_jornada_reports`.

El JSON actual `app/api/predictions.json` **no se sobrescribe**. La app estática sigue funcionando con el baseline hasta que se integre la Fase 4.

## 15. Errores y fallbacks

| Situación | Comportamiento |
|---|---|
| Servidor LLM caído | Se aborta con error claro; no se escribe salida parcial. `--dry-run` sigue funcionando. |
| Timeout en un partido | 2 reintentos; si falla, ajuste 0 y flag `ai_failed`. |
| JSON inválido | 1 reparación; si falla, ajuste 0 y flag. |
| `match_id` incorrecto | Se descarta la respuesta. |
| Datos insuficientes | `skip_ai`, baseline intacto. |
| Modelo devuelve ajustes fuera de rango | Se recortan; se registra el recorte. |
| Mongo no responde | Fallback a JSON local; si tampoco, error claro. |

Nunca se debe escribir un resultado final que mezcle partidos con y sin IA sin marcarlo. Cada partido lleva `ai_status`: `applied`, `skipped`, `failed`.

## 16. Tests

- **Unitarios:**
  - `context.py`: construcción del dossier, campos faltantes, `data_quality`, no leakage por fecha.
  - `schemas.py`: validación de JSON, rangos, suma cero, longitudes.
  - `aggregator.py`: clamping, suma cero, normalización, topes, floors, discrepancia baseline/IA.
  - `prompts.py`: renderizado estable y delimitación de datos no confiables.
  - `match_matching.py`: emparejamiento de nombres normalizados.
- **Integración:**
  - Servidor OpenAI-compatible falso con respuestas canned; pipeline completo con 2 partidos.
  - Test de fallback: respuesta inválida → ajuste 0.
  - Test de `--dry-run`: no hace llamadas de red.
- **LLM real:** marcados `@pytest.mark.llm`, fuera de CI, ejecución manual.
- **Backtest:** test con datos sintéticos pequeños y métricas conocidas.

No se añaden dependencias de red en CI. `httpx` y `pydantic` ya están instalados; `openai` también, pero se puede usar `httpx` directamente para reducir acoplamiento. Decisión de implementación: usar `httpx` con el endpoint `/v1/chat/completions` y JSON mode, sin SDK.

## 17. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Alucinación de datos | Dossier cerrado, `data_gaps`, ajustes acotados, validación y fallback. |
| Conformidad en el debate | Una sola ronda, digest corto, shrink si cambia el signo, conservar el original. |
| Agentes correlacionados | Cada partido tiene contexto distinto; no se usan 15 copias del mismo prompt. |
| VRAM insuficiente | Concurrencia configurable, contexto 4k, modelo 8B de fallback. |
| Latencia alta | Batch de 5–12 min aceptable; `--limit` para pruebas; caché de dossiers. |
| Sobreajuste al backtest | Shadow mode, no tunear con la misma muestra, reportar tamaño muestral. |
| Deriva del modelo | Registrar modelo/versión; fijar seed; no actualizar sin re-evaluar. |
| Prompt injection desde scraped data | Datos delimitados y etiquetados como no confiables; sin herramientas ni ejecución. |
| Coste eléctrico | Irrelevante para 5–12 min/semana; se registra duración. |

## 18. Fases

0. **Fase -1 — Fix del baseline (commit separado):** `MatchStatus.FINISHED` en los históricos de `analyze_quiniela.py` y `generate_predictions.py`, con test de que el Poisson usa el histórico. Re-baselinear la app y documentar el antes/después.
1. **Fase 0 — Andamiaje:** `src/ai/` con settings, schemas, cliente, fake server y tests. Sin modelo real.
2. **Fase 1 — Análisis:** context builder, 15 analistas, agregador, CLI y salidas. Modelo real con `--limit`.
3. **Fase 2 — Contraste e informe:** ronda de debate, informe de jornada, flags y metadatos.
4. **Fase 3 — Validación:** shadow mode como principal; walk-forward de ~5 semanas como indicador; métricas y documentación.
5. **Fase 4 — Integración (opcional):** mostrar la capa IA en la app estática.

Cada fase debe dejar tests verdes y no romper `python main.py analyze`.

## 19. Lo que queda al builder

- Elegir el modelo concreto tras la prueba de encaje (8B vs 12B/14B, Qwen vs Gemma vs Llama).
- Decidir Ollama vs llama.cpp según la prueba; el cliente ya abstrae el endpoint.
- Ajustar la redacción de los prompts y el tamaño del digest de debate.
- Decidir si el informe de jornada lo redacta un LLM o una plantilla determinista (recomendación: plantilla + resumen LLM opcional).
- Decidir si se guardan los raw responses (útil para debug, pero ocupan espacio).
- Validar el fix de `status` con datos reales y documentar el antes/después de la app.

## 20. Criterios de aceptación

- `python main.py analyze` genera `app/api/predictions.json` con `factors`, `predicted_score` y `quiniela_match_number`.
- El fix de `status` hace que `_get_recent_team_metrics` cuente partidos y no devuelva el fallback `1.2`; queda documentado el antes/después.
- `python main.py analyze-ai --dry-run --limit 3` construye 3 dossiers válidos sin llamar al modelo.
- Con el modelo local, `python main.py analyze-ai --limit 3` produce JSON válido, ajustes dentro de límites y suma cero.
- `python main.py analyze-ai` procesa los 15 partidos, escribe `app/api/predictions_ai.json`, la copia en `data/processed/` y el informe, sin tocar `app/api/predictions.json`.
- Si el servidor LLM está caído o devuelve basura, el pipeline falla de forma controlada o cae al baseline, sin corromper salidas.
- Tests unitarios e integración verdes; tests LLM reales separados.
- Shadow mode produce métricas comparables baseline vs IA; el walk-forward de 5 semanas se reporta como indicativo.
- Documentación en `README.md` con instalación, configuración y uso.
