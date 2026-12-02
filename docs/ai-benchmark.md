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

## Decisión

- Mantener `qwen2.5:7b-instruct-q4_K_M` y `LLM_CONCURRENCY=3` para la Fase 1.
- Probar un 12B/14B Q4_K_M solo si se quiere mejorar el razonamiento y hay
  margen de VRAM; con 12 GB el 7B deja unos 5.8 GB libres.
- Revisar el prompt para exigir que `reasoning` explique el signo recomendado,
  no solo los factores del partido.
