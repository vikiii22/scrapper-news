"""
Script para analizar la quiniela de la jornada.
"""
import sys
from pathlib import Path
import json

# Configurar sys.path para incluir la raíz del proyecto y src
project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.append(str(project_root))
if str(project_root / 'src') not in sys.path:
    sys.path.append(str(project_root / 'src'))

try:
    from utils.mongo_loader import load_mongo_data, save_mongo_data
    HAS_MONGO = True
except ImportError:
    HAS_MONGO = False
    print("MongoDB no disponible, usando archivos JSON locales.")

from config.settings import PROCESSED_DATA_DIR, RAW_DATA_DIR, DATA_DIR
from analysis.predictor import PredictionEngine
from analysis.quiniela import QuinielaAnalyzer
from ai.baseline import prediction_to_baseline_entry
from models.match import MatchStatus, match_from_raw
from scrapers.losilla_scraper import LosillaScraper

_MONGO_DOWN = False

def load_local_data(collection_name):
    """Carga datos solo desde los JSON locales."""
    file_name = f"{collection_name}.json"
    search_paths = [RAW_DATA_DIR / file_name, DATA_DIR / file_name]

    for path in search_paths:
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
    return []

def load_data(collection_name):
    """Carga datos de Mongo o de archivo local JSON."""
    global _MONGO_DOWN
    if HAS_MONGO and not _MONGO_DOWN:
        try:
            data = load_mongo_data(collection_name)
            if data:
                return data
        except Exception:
            _MONGO_DOWN = True

    return load_local_data(collection_name)

def main(refresh=True):
    """Función principal para el análisis de la quiniela."""
    if refresh:
        try:
            from scrapers.football_data_uk import refresh_historical_data

            historicos = refresh_historical_data()
            print(
                "Históricos actualizados desde football-data.co.uk: "
                f"temporada {historicos['season_code']} "
                f"({historicos['la_liga_matches']} La Liga, "
                f"{historicos['segunda_matches']} Segunda)."
            )
        except Exception as exc:
            print(
                "Advertencia: no se pudieron actualizar los históricos "
                f"automáticamente: {exc}"
            )
            print("Se usarán los históricos locales.")

        try:
            from scrapers.quiniela15 import refresh_local_quiniela

            jornada, total = refresh_local_quiniela()
            print(
                f"Quiniela actualizada desde Quiniela15: "
                f"jornada {jornada}, {total} partidos."
            )
        except Exception as exc:
            print(
                "Advertencia: no se pudo actualizar la quiniela "
                f"automáticamente: {exc}"
            )
            print("Se usarán los datos locales.")

    print("Iniciando análisis de la quiniela con datos locales...")

    # Cargar datos necesarios usando la función robusta
    quiniela_matches = load_data("quiniela_matches")
    if not quiniela_matches:
        print("Error: No se encontraron partidos de la quiniela.")
        return

    la_liga_standings = load_data("la_liga_standings")
    segunda_standings = load_data("segunda_standings")
    standings = la_liga_standings + segunda_standings if la_liga_standings and segunda_standings else []

    la_liga_matches = load_data("la_liga_all_matches")
    segunda_matches = load_data("segunda_all_matches")
    historical_matches_raw = la_liga_matches + segunda_matches


    # Convertir datos raw a objetos Match
    historical_matches = []
    for m in historical_matches_raw:
        if m.get("home_score") is None or m.get("away_score") is None:
            continue
        try:
            historical_matches.append(
                match_from_raw(m, status=MatchStatus.FINISHED)
            )
        except (KeyError, TypeError):
            continue # Ignorar partidos con datos incompletos

    # Cargar partidos globales (Mongo o JSON local)
    global_matches = load_data("global_recent_matches")

    # Obtener porcentajes de Losilla para la quiniela
    losilla_data = {}
    try:
        losilla_scraper = LosillaScraper()
        # Intentar determinar jornada y temporada de los datos de quiniela
        # Si no está disponible, usar valores actuales
        jornada = quiniela_matches[0].get('jornada', 46) if quiniela_matches else 46
        temporada = quiniela_matches[0].get('temporada', 2026) if quiniela_matches else 2026
        
        print(f"Obteniendo porcentajes de Losilla para jornada {jornada}, temporada {temporada}...")
        losilla_data = losilla_scraper.get_all_percentages(jornada=jornada, temporada=temporada)
        print(f"Porcentajes de Losilla obtenidos para {len(losilla_data)} partidos")
    except Exception as e:
        print(f"Advertencia: No se pudieron obtener porcentajes de Losilla: {e}")
        print("Continuando sin datos de Losilla...")

    # Inicializar el motor de predicción y el analizador de quiniela
    predictor = PredictionEngine(historical_matches=historical_matches, standings=standings)
    analyzer = QuinielaAnalyzer(
        predictor=predictor, 
        global_matches=global_matches,
        losilla_data=losilla_data
    )

    # Cargar próximos partidos (Mongo o JSON local)
    la_liga_next = load_data("la_liga_next_matches")
    segunda_next = load_data("segunda_next_matches")
    upcoming_matches = la_liga_next + segunda_next

    # Generar apuestas
    quiniela_ticket = analyzer.generate_quiniela_bets(quiniela_matches, upcoming_matches)

    # Guardar resultados
    output_path = PROCESSED_DATA_DIR / "quiniela_predictions.json"
    
    # Convertir a formato serializable
    output_data = []
    for bet in quiniela_ticket.bets:
        p = bet.prediction
        match_data = prediction_to_baseline_entry(p, bet.match_number)
        output_data.append(match_data)

    # Exportar en archivo estático para GitHub Pages ANTES de save_mongo_data
    # (pymongo muta los dicts añadiendo _id:ObjectId al hacer insert_many)
    app_api_dir = project_root / "app" / "api"
    app_api_dir.mkdir(parents=True, exist_ok=True)
    with open(app_api_dir / "predictions.json", "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=4)

    try:
        save_mongo_data("quiniela_predictions", output_data)
    except Exception as exc:
        print(f"Advertencia: no se pudo guardar en MongoDB: {exc}")

    print(f"Análisis de la quiniela completado. Resultados guardados en MongoDB y en {app_api_dir / 'predictions.json'}")

if __name__ == "__main__":
    main()
