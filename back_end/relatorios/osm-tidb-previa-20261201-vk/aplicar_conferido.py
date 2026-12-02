"""Executa o CLI existente, recusando qualquer mudança no plano revisado."""
import json
from pathlib import Path
import sys

PASTA = Path(__file__).resolve().parent
ROOT = PASTA.parents[1]
sys.path.insert(0, str(ROOT))

from scripts import sincronizar_osm_online as cli
from services.operacao_osm import canonico
from services.osm_online import ErroOSM


def main():
    previa = json.loads((PASTA / "relatorio.json").read_text(encoding="utf-8"))
    if previa.get("status") != "ok" or previa.get("modo") != "dry-run":
        raise ErroOSM("previa_nao_aprovada")
    original = cli.sincronizar

    def conferir(catalogo, plano, postos):
        """Compara os itens e metadados reconstruídos sob locks antes do commit."""
        if catalogo["inseridos"] or catalogo["vinculados"]:
            raise ErroOSM("insercao_ou_vinculo_nao_previsto")
        if canonico(catalogo["itens"]) != canonico(previa["catalogo"]["itens"]):
            raise ErroOSM("catalogo_mudou_apos_previa")
        if canonico(plano) != canonico(previa["plano_metadados"]):
            raise ErroOSM("metadados_mudaram_apos_previa")

    def sincronizar_conferido(*args, **kwargs):
        kwargs["validar_plano"] = conferir
        return original(*args, **kwargs)

    cli.sincronizar = sincronizar_conferido
    try:
        return cli.main([
            "--arquivo", str(PASTA / "fonte.json"),
            "--sha256", previa["sha256_fonte"],
            "--banco", "litro_de_ouro", "--env-file", str(ROOT / ".env"),
            "--aplicar", "--saida", str(PASTA.parent / "osm-tidb-aplicacao-20261201-vk"),
        ])
    finally:
        cli.sincronizar = original


if __name__ == "__main__":
    raise SystemExit(main())
