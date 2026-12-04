import argparse
import sys
from pathlib import Path

# Añadir el directorio src al path para poder importar los módulos
sys.path.append(str(Path(__file__).resolve().parent / 'src'))

def run_collect_data(args):
    """Ejecuta el script de recolección de datos."""
    print("Ejecutando recolección de datos...")
    from scripts.collect_data import main as collect_data_main
    collect_data_main()

def run_analyze_quiniela(args):
    """Ejecuta el script de análisis de la quiniela."""
    print("Ejecutando análisis de la quiniela...")
    from scripts.analyze_quiniela import main as analyze_quiniela_main
    analyze_quiniela_main(refresh=not getattr(args, 'no_refresh', False))

def run_generate_predictions(args):
    """Ejecuta el script de generación de predicciones."""
    print("Ejecutando generación de predicciones...")
    from scripts.generate_predictions import main as generate_predictions_main
    generate_predictions_main()

def run_all(args):
    """Ejecuta toda la pipeline: recolección y análisis."""
    print("=== INICIANDO PIPELINE COMPLETA ===")
    run_collect_data(args)
    print("\n" + "="*30 + "\n")
    run_analyze_quiniela(args)
    print("=== PIPELINE COMPLETADA ===")

def run_analyze_ai(args):
    """Ejecuta la capa IA sobre la jornada actual."""
    print("Ejecutando capa IA...")
    from src.ai.pipeline import main as ai_pipeline_main
    return ai_pipeline_main(sys.argv[2:])

def main():
    """Función principal del CLI."""
    parser = argparse.ArgumentParser(description="Quiniela Predictor CLI")
    
    # Si no hay argumentos, por defecto mostramos ayuda o ejecutamos todo.
    # Para ser amigable, añadimos un comando 'all' y si no se pasa nada, sugerimos.
    subparsers = parser.add_subparsers(dest='command', help='Comandos disponibles')

    # Comando para recolectar datos
    parser_collect = subparsers.add_parser('collect', help='Recolecta todos los datos de las fuentes (scrapers).')
    parser_collect.set_defaults(func=run_collect_data)

    # Comando para analizar la quiniela
    parser_analyze = subparsers.add_parser('analyze', help='Analiza la quiniela de la jornada.')
    parser_analyze.add_argument('--no-refresh', action='store_true', help='Usa los datos locales sin descargar la jornada actual.')
    parser_analyze.set_defaults(func=run_analyze_quiniela)

    # Comando para generar predicciones
    parser_predict = subparsers.add_parser('predict', help='Genera predicciones para los próximos partidos.')
    parser_predict.set_defaults(func=run_generate_predictions)

    # Comando para la capa IA local
    parser_ai = subparsers.add_parser('analyze-ai', help='Analiza la jornada con la capa IA local.')
    parser_ai.add_argument('--baseline')
    parser_ai.add_argument('--app-api-dir')
    parser_ai.add_argument('--processed-dir')
    parser_ai.add_argument('--jornada', type=int)
    parser_ai.add_argument('--model')
    parser_ai.add_argument('--no-debate', action='store_true')
    parser_ai.add_argument('--concurrency', type=int)
    parser_ai.add_argument('--limit', type=int)
    parser_ai.add_argument('--dry-run', action='store_true')
    parser_ai.set_defaults(func=run_analyze_ai)
    
    # Comando para ejecutar todo
    parser_all = subparsers.add_parser('all', help='Ejecuta recolección y análisis secuencialmente.')
    parser_all.set_defaults(func=run_all)

    # Si se ejecuta sin argumentos, simulamos el comando 'all' o mostramos ayuda
    if len(sys.argv) == 1:
        # Opción A: Ejecutar todo por defecto (lo que el usuario espera)
        args = parser.parse_args(['all'])
    else:
        args = parser.parse_args()
        
    if hasattr(args, 'func'):
        return args.func(args)
    parser.print_help()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
