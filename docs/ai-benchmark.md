# Prueba de encaje del modelo local

Estado: **pendiente de ejecución manual**. En el entorno donde se implementó esta
rama no hay Ollama instalado ni un servidor escuchando en `localhost:11434`, así
que no se han podido medir VRAM, latencia ni calidad real.

## Requisitos

- Ollama para Windows instalado y en el `PATH`.
- Un modelo Q4_K_M descargado, por ejemplo:
  `ollama pull qwen2.5:8b-instruct-q4_K_M`.
- Variables del servidor:
  `OLLAMA_CONTEXT_LENGTH=4096`, `OLLAMA_NUM_PARALLEL=3`,
  `OLLAMA_MAX_LOADED_MODELS=1`.
- `LLM_MODEL` configurado en `.env`.

## Procedimiento

```bash
# Baseline actualizado (incluye quiniela_match_number)
python main.py analyze

# Prueba corta
python main.py analyze-ai --limit 3

# Mientras corre, en otra terminal
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
```

## Resultados

| Modelo | VRAM pico | Tokens/s | Tiempo 3 partidos | JSON válido | Calidad cualitativa |
| --- | --- | --- | --- | --- | --- |
| pendiente | | | | | |

## Decisión

- Si hay OOM o el tiempo supera los 15 minutos: bajar a un 8B o usar
  `LLM_CONCURRENCY=2`.
- Si sobra VRAM y la calidad mejora: probar un 12B/14B Q4_K_M.
- Documentar aquí el modelo y la concurrencia elegidos.
