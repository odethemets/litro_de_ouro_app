"""Captura municipal validada para consumo por workflow; sem modo de escrita no banco."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from services.operacao_osm import capturar_fonte


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--tentativas", type=int, default=2, choices=(1, 2, 3))
    parser.add_argument("--max-espera", type=int, default=60)
    args = parser.parse_args(argv)
    try:
        resultado = capturar_fonte(args.saida, tentativas=args.tentativas, max_espera=args.max_espera)
        if os.environ.get("GITHUB_OUTPUT"):
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
                stream.write("sha256_fonte=" + resultado["sha256_fonte"] + "\n")
        print(json.dumps(resultado, ensure_ascii=False))
        return 0
    except Exception as erro:
        print(json.dumps(dict(status="falha", erro_tipo=type(erro).__name__, gravacao_banco_habilitada=False)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
