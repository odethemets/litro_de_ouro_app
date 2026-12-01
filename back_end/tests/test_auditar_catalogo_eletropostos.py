"""Auditoria por chave externa, sem rede ou escrita no banco."""
import copy
from pathlib import Path
import sys
import unittest
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import auditar_catalogo_eletropostos as cli


class AuditoriaCatalogoTests(unittest.TestCase):
    def setUp(self):
        itens, _ = cli.importador.carregar_fonte(ROOT / "scripts/eletropostos_joao_pessoa_seed.json")
        self.itens = itens[:1]
        self.posto = dict(self.itens[0]["posto"], id=901)
        self.oferta = dict(posto_id=901, combustivel_codigo="recarga_eletrica",
                           disponivel_manual=1, disponivel_osm=None)
        self.mapa = {self.posto["mapbox_id"]: 901}

    def conferir(self, postos=None, ofertas=None, unidade="kWh"):
        return cli.conferir(self.itens, [self.posto] if postos is None else postos,
                            [self.oferta] if ofertas is None else ofertas, unidade, self.mapa)[0]

    def test_confere_id_real_sem_usar_id_do_seed(self):
        resultado = self.conferir()
        self.assertEqual(resultado["id_real"], 901)
        self.assertEqual(resultado["divergencias"], [])

    def test_ausente_ou_duplicada_nao_confirma_carga(self):
        for postos in ([], [self.posto, self.posto]):
            with self.subTest(quantidade=len(postos)):
                self.assertIn("quantidade_de_estacoes_diferente_de_um", self.conferir(postos)["divergencias"])

    def test_divergencia_de_campos_e_id_e_identificada(self):
        atual = dict(self.posto, id=902, horario_funcionamento="Outro", latitude="-8.0")
        divergencias = self.conferir([atual])["divergencias"]
        for campo in ("id_diverge_do_relatorio", "horario_funcionamento", "latitude"):
            self.assertIn(campo, divergencias)

    def test_oferta_e_unidade_sao_conferidas(self):
        resultado = self.conferir(ofertas=[], unidade="L")
        self.assertIn("unidade", resultado["divergencias"])
        self.assertIn("oferta_de_recarga_ausente_ou_duplicada", resultado["divergencias"])

    def test_negativa_existente_nao_e_corrigida(self):
        self.oferta["disponivel_manual"] = 0
        resultado = self.conferir()
        self.assertEqual(resultado["oferta"]["disponivel_manual"], 0)
        self.assertEqual(resultado["divergencias"], [])

    def test_auditoria_so_emite_select_e_ausencia_de_preco_permanece_nula(self):
        teste = self

        class Conexao:
            def __init__(self):
                self.sql = []
                self.rows = []

            def cursor(self):
                return self

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def execute(self, sql, params):
                teste.assertTrue(sql.startswith("SELECT "))
                self.sql.append(sql)
                if "DATABASE()" in sql:
                    self.rows = [dict(banco="litro_de_ouro", versao="TiDB teste")]
                elif "FROM postos WHERE" in sql:
                    self.rows = [teste.posto]
                elif "FROM postos_combustiveis" in sql:
                    self.rows = [teste.oferta]
                elif "FROM combustiveis" in sql:
                    self.rows = [dict(unidade="kWh")]
                elif "FROM registos_preco" in sql:
                    self.rows = []
                else:
                    raise AssertionError("Consulta inesperada.")

            def fetchall(self):
                return copy.deepcopy(self.rows)

        conn = Conexao()
        recarga: dict[str, Any] = dict(codigo="recarga_eletrica", unidade="kWh", preco=None)
        catalogo = [dict(id=901, combustiveis=[recarga])]
        with patch.object(cli, "consultar_catalogo", return_value=catalogo) as consultar:
            resultado = cli.auditar(conn, self.itens, self.mapa)
        self.assertEqual(resultado["status"], "ok")
        self.assertEqual(resultado["resumo"]["precos_existentes"], 0)
        self.assertEqual(len(conn.sql), 5)
        self.assertEqual(consultar.call_args.args[4][0], ["recarga_eletrica"])
        recarga["preco"] = 2.15
        with patch.object(cli, "consultar_catalogo", return_value=catalogo):
            resultado = cli.auditar(conn, self.itens, self.mapa)
        self.assertEqual(resultado["status"], "divergencias")
        self.assertIn("preco_sem_registro_observado", resultado["estacoes"][0]["divergencias"])


if __name__ == "__main__":
    unittest.main()
