# Prueba de encaje del modelo local

Estado: **ejecutada** el 2026-12-02 en Windows con Docker Desktop + Ollama.

## Entorno

- GPU: NVIDIA GeForce RTX 3060, 12 GB.
- Docker 28.3.3 con runtime `nvidia`; contenedor `ollama/ollama:latest`.
- Ollama 0.40.19 dentro del contenedor.
- Variables del servidor: `OLLAMA_CONTEXT_LENGTH=4096`,
  `OLLAMA_NUM_PARALLEL=3`, `OLLAMA_MAX_LOADED_MODELS=1`.
- Modelo: `qwen2.5:7b-instruct-q4_K_M` (4.7 GB).
- Capa IA: concurrencia 3, una ronda de debate.

Comando del contenedor:

```bash
docker run -d --gpus=all --name ollama -p 11434:11434 \
  -v ollama:/root/.ollama \
  -e OLLAMA_CONTEXT_LENGTH=4096 \
  -e OLLAMA_NUM_PARALLEL=3 \
  -e OLLAMA_MAX_LOADED_MODELS=1 \
  ollama/ollama:latest
```

## Resultados

| Métrica | Valor |
| --- | --- |
| Modelo | `qwen2.5:7b-instruct-q4_K_M` |
| VRAM pico observada | 6405 MiB / 12288 MiB |
| Generación | ~60.7 tokens/s |
| Tiempo de pared (3 partidos) | 21 s (incluye arranque) |
| Tiempo interno del pipeline | 16.9 s |
| JSON válido | 3/3 análisis; 0 fallidos |
| Debate | 0 revisiones aplicadas (sin cambio) |
| Discrepancias baseline/IA | 0 |
| Partidos marcados `dudoso` | 2/3 |

## Calidad cualitativa

- **q1 Girona FC vs Athletic Club:** ajuste `+3.0` al `1`, pero el razonamiento
  sugiere que el empate puede ser el resultado más probable. Hay una
  inconsistencia interna entre `recommended_sign` y `reasoning`, aunque el
  ajuste queda dentro de los límites.
- **q2 Atlético Madrid vs Getafe:** el razonamiento y el ajuste `+3.0` al `1`
  son coherentes con la posición y la forma local.
- **q3 Real Oviedo vs Valencia:** el ajuste `+3.0` al `2` es coherente con la
  forma y la tabla.

Conclusión: el JSON es estable y la latencia es buena para una jornada de 15
partidos con concurrencia 3. La ronda de debate no cambió ningún análisis en
esta muestra. El principal punto a mejorar es la coherencia entre el signo
recomendado y el razonamiento en modelos pequeños.

## Incidencia encontrada y corregida

El prompt inicial mostraba `"recommended_sign": "1|X|2"` como ejemplo de
schema. El modelo copió literalmente `"1|X|2"` y los tres análisis fallaron la
validación. Se cambió el ejemplo a `"1"` y se añadió una regla explícita:
`recommended_sign` debe ser exactamente `"1"`, `"X"` o `"2"`.

## Contraste de sesgo local

La prueba con `home_bias_check` revisa que, cuando el baseline favorece al
local y el visitante rinde mejor fuera, el informe incluya
`baseline_challenge` y `home_bias_assessment`. Si la muestra es <5, el modelo
puede usar `prior_knowledge`, siempre marcado como conocimiento general.

Resultado de la prueba con `qwen2.5:7b-instruct-q4_K_M` (jornada 46, 3 partidos):

- 2/3 análisis aplicados; 1 fallido por incoherencia entre `recommended_sign`
  y `adjustments`.
- Los tres dossiers detectaron el bloque `home_bias_check` (riesgo `high`,
  `medium` y `low`).
- El modelo rellenó `data_evidence` con evidencias del dossier y dejó
  `prior_knowledge` vacío en esta muestra.
- El primer intento copió valores literales del schema de ejemplo
  (`away_ppp 2.0`, `Elche compite bien fuera`); se corrigió el prompt para
  usar placeholders vacíos y prohibir explícitamente copiarlos.
- Se añadieron validadores estrictos: suma de ajustes 0, el ajuste del signo
  recomendado debe ser el mayor, `data_evidence` obligatorio si hay
  `baseline_challenge`, y coherencia entre `prior_knowledge` y `used_prior`.
  Un análisis incoherente se marca `failed` y no se aplica.

Para reducir el fallido restante: probar un 12B/14B Q4_K_M o permitir una
segunda reparación de schema. No relajar los validadores sin medir el efecto:
el objetivo es que el ajuste aplicado sea lógico, no solo que el JSON valide.

## Decisión

- Mantener `qwen2.5:7b-instruct-q4_K_M` y `LLM_CONCURRENCY=3` para la Fase 1.
- Probar un 12B/14B Q4_K_M solo si se quiere mejorar el razonamiento y hay
  margen de VRAM; con 12 GB el 7B deja unos 5.8 GB libres.
- Revisar el prompt para exigir que `reasoning` explique el signo recomendado,
  no solo los factores del partido.
