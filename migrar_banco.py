"""Entrada de compatibilidade; a implementação oficial permanece em back_end/scripts."""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parent / "back_end"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
from scripts import migrar_banco as _oficial


def main(argv=None):
    return _oficial.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
