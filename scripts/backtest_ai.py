"""Backtest walk-forward del motor base (indicador, no prueba estadística)."""
import argparse
import json
from pathlib import Path
import sys

project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.append(str(project_root))

from src.ai.backtest import compute_metrics, walk_forward_baseline
from src.config.settings import DATA_DIR, RAW_DATA_DIR


def load_data(collection_name: str):
    """Carga datos de Mongo o de los JSON locales."""
    try:
        from src.utils.mongo_loader import load_mongo_data

        data = load_mongo_data(collection_name)
        if data:
            return data
    except Exception:
        pass

    for path in (
        RAW_DATA_DIR / f"{collection_name}.json",
        DATA_DIR / f"{collection_name}.json",
    ):
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return []


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Backtest walk-forward del motor determinista."
    )
    parser.add_argument(
        "--min-history",
        type=int,
        default=20,
        help="Partidos previos mínimos para predecir un partido (default: 20).",
    )
    parser.add_argument(
        "--with-ai",
        action="store_true",
        help="Reservado para comparar con la capa IA en una fase posterior.",
    )
    args = parser.parse_args(argv)

    if args.with_ai:
        print("La comparación con IA aún no está implementada; se ejecuta el baseline.")

    matches = load_data("la_liga_all_matches") + load_data("segunda_all_matches")
    rows = walk_forward_baseline(matches, min_history=args.min_history)
    metrics = compute_metrics(
        [row["probs"] for row in rows],
        [row["result"] for row in rows],
    )

    print(f"n={metrics.n}")
    print(f"accuracy={metrics.accuracy:.4f}")
    print(f"log_loss={metrics.log_loss:.4f}")
    print(f"brier={metrics.brier:.4f}")
    if metrics.n < 50:
        print(
            "Advertencia: muestra insuficiente (<50). "
            "El backtest es solo un indicador; usa shadow mode como validación."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
