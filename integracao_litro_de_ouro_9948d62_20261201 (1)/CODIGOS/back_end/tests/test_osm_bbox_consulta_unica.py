"""Execução real do CLI bbox; fonte simulada, sem rede e sem banco."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import importar_postos_osm as cli


class ConsultaBboxTests(unittest.TestCase):
    def rodar(self):
        with contextlib.redirect_stdout(io.StringIO()), patch.object(
            cli.osm, "area_configurada", return_value=(-7.30, -35.05, -6.95, -34.75),
        ):
            return cli.main(["--buscar", "--bbox=-7.15,-34.9,-7.1,-34.85", "--somente-fonte"],
                            get_conn=lambda: self.fail("Banco proibido."))

    def test_primeira_resposta_nao_e_descartada_por_segunda_chamada(self):
        sucesso = ({"elements": []}, {"tentativas": 1})
        falha = cli.osm.OSMIndisponivel("Não deveria consultar outra vez.")
        with patch.object(cli.osm, "consultar_com_contingencia", side_effect=[sucesso, falha]) as consulta:
            self.assertEqual(self.rodar(), 0)
        consulta.assert_called_once()

    def test_falha_da_fonte_nao_provoca_segunda_consulta_no_cli(self):
        with patch.object(cli.osm, "consultar_com_contingencia", side_effect=cli.osm.OSMIndisponivel("Falha sintética.")) as consulta:
            self.assertEqual(self.rodar(), 2)
        consulta.assert_called_once()


if __name__ == "__main__":
    unittest.main()
