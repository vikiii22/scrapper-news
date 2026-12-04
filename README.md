# AI Soccer Quiniela Predictor

Sistema avanzado de análisis y predicción de resultados de fútbol (La Liga y Segunda División), especializado en generar pronósticos para **La Quiniela** utilizando análisis multifactorial e IA simbólica.

## 🚀 Características Principales

El sistema utiliza un motor de predicción ponderado que evalúa múltiples factores para determinar la probabilidad de victoria (1, X, 2):

- **📊 Análisis de Clasificación (Nuevo):** Compara la "fuerza relativa" de los equipos basándose en su posición y puntos actuales en la tabla.
- **🤕 Impacto de Jugadores (Nuevo):**
  - Detecta **bajas/lesiones** en tiempo real scrapeando Sofascore.
  - Analiza la **calidad de la plantilla titular** comparando ratings promedio.
- **🌥️ Factor Climático:** Evalúa si la lluvia, viento o temperaturas extremas benefician al local o afectan al juego.
- **🏠 Factor Campo:** Pondera la ventaja de jugar en casa vs. el rendimiento visitante.
- **📈 Racha (Form):** Analiza los últimos 5 partidos y la tendencia de resultados.
- **⚔️ H2H (Cara a cara):** Histórico de enfrentamientos directos entre ambos equipos.
- **📅 Descanso:** Penalización por calendarios apretados (menos de 72h de descanso).
- **🏆 Importancia:** Detecta si un equipo se juega el título, Europa o el descenso.

## 🛠️ Tecnologías

- **Python 3.10+**
- **Playwright:** Scraping dinámico de alineaciones y bajas (Sofascore).
- **Pandas:** Procesamiento de datos estadísticos.
- **Pytest:** Testeo unitario.

## 📋 Requisitos e Instalación

1. **Clonar el repositorio:**
   ```bash
   git clone <repo-url>
   cd scrapper-news-1
   ```

2. **Crear entorno virtual (recomendado):**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Linux/Mac
   .venv\Scripts\activate     # Windows
   ```

3. **Instalar dependencias:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Instalar navegadores de Playwright:**
   Necesario para el scraping de jugadores.
   ```bash
   playwright install chromium
   ```

## 💻 Uso

### Generar Predicciones de la Quiniela
El comando principal descarga los datos más recientes, filtra los partidos del boleto actual de la Quiniela y genera el JSON de predicciones ordenado.

```bash
python main.py predict
```

Esto generará el archivo `data/processed/upcoming_match_predictions.json` con:
- Probabilidades % (1, X, 2).
- Confianza del pronóstico.
- Orden del boleto (1 al 15).

### Actualizar Datos (Scraping Manual)
Si solo quieres actualizar las bases de datos (clasificaciones, resultados históricos):

```bash
python main.py scrape
```

## 🧠 Capa de analistas IA local

La capa IA es una **segunda opinión acotada**: no calcula el 1X2 desde cero ni sustituye al motor determinista. Quince analistas (uno por partido) proponen ajustes de probabilidad, contrastan una vez entre ellos y un agregador determinista decide los números finales. Si la IA falla o no hay modelo, el motor sigue siendo la referencia.

### Instalación de Ollama

1. Instala [Ollama para Windows](https://ollama.com/download) (o el equivalente de tu sistema).
2. Descarga un modelo pequeño en cuantización Q4. Empieza por un 8B si tienes poca VRAM:
   ```bash
   ollama pull qwen2.5:7b-instruct-q4_K_M
   ```
   Con una RTX 3060 de 12 GB se puede probar también un 12B/14B Q4_K_M.
3. Configura el contexto y el paralelismo del servidor antes de arrancarlo:
   ```bash
   set OLLAMA_CONTEXT_LENGTH=4096
   set OLLAMA_NUM_PARALLEL=3
   set OLLAMA_MAX_LOADED_MODELS=1
   ```

Alternativa con Docker (probada con una RTX 3060 de 12 GB):

```bash
docker run -d --gpus=all --name ollama -p 11434:11434 \
  -v ollama:/root/.ollama \
  -e OLLAMA_CONTEXT_LENGTH=4096 \
  -e OLLAMA_NUM_PARALLEL=3 \
  -e OLLAMA_MAX_LOADED_MODELS=1 \
  ollama/ollama:latest
docker exec ollama ollama pull qwen2.5:7b-instruct-q4_K_M
```

### Variables de entorno

Copia `.env.example` a `.env` y rellena `LLM_MODEL` con el nombre exacto del modelo descargado. Los límites (`AI_WEIGHT`, `AI_ADJUSTMENT_LIMIT`, `AI_MAX_DEVIATION`, `AI_MIN_DATA_QUALITY`) tienen defaults seguros; no hace falta tocarlos para la primera prueba.

### Uso

```bash
# 1. Descarga la jornada actual y los históricos actuales, y genera el baseline
python main.py analyze
# Fuentes: Quiniela15 (jornada) y football-data.co.uk (resultados y clasificaciones)
# Si no hay red o quieres usar los JSON locales:
python main.py analyze --no-refresh

# 2. Ejecuta la capa IA sobre ese baseline
python main.py analyze-ai

# Al terminar, imprime el 1X2 final y el razonamiento aplicado de cada partido.

# Inspecciona los dossiers sin llamar al modelo
python main.py analyze-ai --dry-run --limit 3

# Prueba corta con un modelo concreto
python main.py analyze-ai --model qwen2.5:7b-instruct-q4_K_M --limit 3
```

Salidas (nunca se sobrescribe `app/api/predictions.json`):

- `app/api/predictions_ai.json`
- `data/processed/upcoming_match_predictions_ai.json`
- `data/processed/ai_jornada_report.json` (contadores, discrepancias, avisos y tiempos)

### Límites y validación

- Cada analista propone como máximo `±6` puntos por signo y la suma debe ser cero.
- El agregador aplica un peso `AI_WEIGHT` y un tope de desviación `±8` respecto al baseline.
- Si el contraste cambia el signo, el ajuste se aplica con peso `×0.6` y se reporta como discrepancia.
- Los partidos con calidad de datos insuficiente se marcan como `skipped`; los fallos de análisis como `failed`.
- El analista contrasta el sesgo local con el split del visitante fuera (`home_bias_check`) y separa `data_evidence` de `prior_knowledge`.
- El backtest walk-forward (`python scripts/backtest_ai.py`) es solo un indicador: el histórico local es corto. La validación principal es **shadow mode**, comparando las predicciones guardadas con los resultados reales.

### Nota sobre resultados

El fix de `MatchStatus.FINISHED` hace que el Poisson use partidos históricos reales. Por eso los números de la app pueden cambiar respecto a versiones anteriores; no es un cambio de pesos, sino una corrección del conteo.

## ⚙️ Configuración

Puedes ajustar los pesos de los factores en `src/config/settings.py`:

```python
FACTOR_WEIGHTS = {
    "home_advantage": 1.0,    # Factor Campo
    "away_performance": -1.0, # Rendimiento Visitante
    "standings": 1.5,         # Posición en Tabla (Peso alto)
    "form": 0.8,              # Estado de forma reciente
    "h2h": 0.6,               # Histórico directo
    "weather": 0.3,           # Clima
    "players": 0.4,           # Bajas y calidad de plantilla
}
```

## 📂 Estructura del Proyecto

```
.
├── data/
│   ├── raw/          # Datos crudos (JSONs de Quiniela, Partidos, Clasificaciones)
│   └── processed/    # Resultados (Predicciones finales)
├── docs/             # Documentación adicional
├── scripts/          # Scripts de ejecución (generate_predictions.py, etc.)
├── src/
│   ├── analysis/     # Motor de predicción y factores (form, h2h, players...)
│   ├── config/       # Settings y constantes
│   ├── models/       # Clases de datos (Match, Player, Prediction)
│   ├── scrapers/     # Motores de scraping (Sofascore, Playwright, Weather)
│   └── utils/        # Utilidades generales
├── main.py           # Punto de entrada
└── requirements.txt
```