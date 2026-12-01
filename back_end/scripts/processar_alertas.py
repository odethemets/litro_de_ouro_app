"""Entrada legada de rodada única; reutiliza o executor oficial de alertas."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.executar_alertas import main as executar


def main(argv=None):
    argumentos = list(sys.argv[1:] if argv is None else argv)
    return executar([*argumentos, "--uma-rodada"])


if __name__ == "__main__":
    raise SystemExit(main())
