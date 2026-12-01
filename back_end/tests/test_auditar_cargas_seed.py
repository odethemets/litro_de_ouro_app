"""Auditor real, arquivos locais e banco simulado; não acessa rede/TiDB."""
import contextlib
import copy
from datetime import datetime
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from typing import Any, TypedDict
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import auditar_cargas_seed as cli


class Banco:
    def __init__(self):
        self.destino = [dict(banco="ensaio", versao="TiDB simulado", fuso_sessao="+00:00")]
        self.postos = [dict(id=1, mapbox_id="osm:node:10", nome="Posto sintético")]
        self.precos: list[dict[str, Any]] = [dict(id=11, posto_id=1, usuario_id=7, tipo_combustivel="Diesel",
                           preco=Decimal("7.08"), data_registro=datetime(2026, 11, 25, 1, 10))]
        self.ofertas = [dict(posto_id=1, combustivel_codigo="diesel", disponivel_osm=None,
                            disponivel_manual=1, manual_atualizado_por=7)]
        self.sql = []
        self.rollbacks = self.fechamentos = self.commits = 0
        self.falhar = self.falhar_rollback = False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        assert sql.lstrip().startswith("SELECT "), "Escrita proibida no teste."
        self.sql.append((sql, params))
        if self.falhar:
            raise RuntimeError("detalhe-privado-sintetico")
        if "DATABASE()" in sql:
            self.resultado = self.destino
        elif "FROM postos WHERE" in sql:
            self.resultado = self.postos
        elif "FROM registos_preco" in sql:
            self.resultado = self.precos
        elif "FROM postos_combustiveis" in sql:
            self.resultado = self.ofertas
        else:
            raise AssertionError("SQL inesperado.")

    def fetchall(self):
        return copy.deepcopy(self.resultado)

    def rollback(self):
        self.rollbacks += 1
        if self.falhar_rollback:
            raise RuntimeError("falha-sintetica-rollback")

    def close(self):
        self.fechamentos += 1

    def commit(self):
        self.commits += 1
        raise AssertionError("Auditor não pode confirmar transação.")


class AuditoriaSeedsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.diesel = self.root / "diesel.json"
        self.eletricos = self.root / "eletricos.json"
        self.saida = self.root / "auditoria.json"
        self.diesel.write_text(json.dumps([dict(
            posto_id=1, mapbox_id="osm:node:10", combustivel_codigo="diesel", valor=7.08,
        )]), encoding="utf-8")
        self.eletricos.write_text(json.dumps([dict(
            id=56, mapbox_id="manual:eletroposto:teste", tipo_posto="Eletroposto",
            oferta=dict(combustivel_codigo="recarga_eletrica"), referencia_kwh=None,
        )]), encoding="utf-8")
        self.banco = Banco()

    def relatorio(self):
        d, fd = cli.carregar(self.diesel, "diesel")
        e, fe = cli.carregar(self.eletricos, "recarga_eletrica")
        return cli.auditar(self.banco, d + e, [fd, fe], "ensaio")

    def executar(self, **kw):
        stdout = io.StringIO()
        with patch.object(cli, "conectar", **kw) as conectar, contextlib.redirect_stdout(stdout):
            codigo = cli.main([
                "--banco", "ensaio", "--diesel", str(self.diesel),
                "--eletropostos", str(self.eletricos), "--relatorio", str(self.saida),
            ])
        return codigo, json.loads(stdout.getvalue()), conectar

    def test_identifica_compatibilidade_sem_autorizar_correcao(self):
        r = self.relatorio()
        self.assertEqual(r["resumo"]["precos_compativeis_por_valor"], 1)
        self.assertEqual(r["vinculos"][0]["estado"], "id_e_chave_coincidem_atualmente")
        self.assertIn("não comprova origem", r["limites"][0])
        self.assertEqual(self.banco.commits, 0)
        self.assertEqual(len(self.banco.sql), 4)

    def test_colisao_de_id_preserva_ambas_as_identidades(self):
        self.banco.postos[0]["mapbox_id"] = "osm:node:999"
        self.banco.postos.append(dict(id=80, mapbox_id="osm:node:10", nome="Outro sintético"))
        v = self.relatorio()["vinculos"][0]
        self.assertEqual(v["estado"], "id_ocupado_por_outra_chave")
        self.assertEqual(v["ids_encontrados_pela_chave"], [80])
        consulta = next(p for q, p in self.banco.sql if "FROM registos_preco" in q)
        self.assertIn(80, consulta)

    def test_chave_em_outro_id_e_posto_ausente(self):
        self.banco.postos[0]["id"] = 80
        v = self.relatorio()["vinculos"]
        self.assertEqual(v[0]["estado"], "chave_encontrada_em_outro_id")
        self.assertEqual(v[1]["estado"], "sem_correspondencia")

    def test_chave_duplicada_nao_e_tratada_como_vinculo_confirmado(self):
        self.banco.postos.append(dict(id=80, mapbox_id="osm:node:10"))
        self.assertEqual(self.relatorio()["vinculos"][0]["estado"], "chave_duplicada_no_banco")

    def test_preserva_precos_de_outros_autores_e_valores(self):
        self.banco.precos.append(dict(id=12, posto_id=1, usuario_id=99,
            tipo_combustivel="Diesel", preco=Decimal("6.99")))
        r = self.relatorio()
        self.assertEqual(len(r["precos"]), 2)
        self.assertEqual(r["precos"][1]["usuario_id"], 99)
        self.assertEqual(r["precos"][1]["referencias_compativeis_por_valor"], [])

    def test_outro_produto_com_mesmo_valor_nao_e_atribuido_ao_seed(self):
        self.banco.precos.append(dict(id=12, posto_id=1, usuario_id=99,
            tipo_combustivel="Gasolina Comum", preco=Decimal("7.08")))
        r = self.relatorio()
        self.assertEqual(len(r["precos"]), 2)
        self.assertEqual(r["precos"][1]["referencias_compativeis_por_valor"], [])
        consulta = next(q for q, _ in self.banco.sql if "FROM registos_preco" in q)
        self.assertNotIn("tipo_combustivel IN", consulta)

    def test_tarifa_ausente_nao_vira_gratuita_ou_preco_observado(self):
        r = self.relatorio()
        self.assertEqual(len(r["precos"]), 1)
        self.assertEqual(r["resumo"]["itens_seed"], 2)

    def test_alias_legado_de_recarga_e_referencia_por_estacao(self):
        dados = json.loads(self.eletricos.read_text())
        dados[0]["referencia_kwh"] = 2.15
        self.eletricos.write_text(json.dumps(dados))
        self.banco.precos = [dict(id=12, posto_id=56, usuario_id=7,
            tipo_combustivel="Recarga Elétrica", preco=Decimal("2.15"))]
        self.assertEqual(self.relatorio()["resumo"]["precos_compativeis_por_valor"], 1)

    def test_nao_atribui_offset_a_datetime_legado(self):
        texto = json.dumps(self.relatorio(), default=cli.serializar)
        self.assertIn('"data_registro": "2026-11-25T01:10:00"', texto)
        self.assertNotIn("2026-11-25T01:10:00Z", texto)

    def test_nao_muda_os_dados_de_entrada_do_banco(self):
        antes = copy.deepcopy(self.banco.precos)
        self.relatorio()
        self.assertEqual(self.banco.precos, antes)

    def test_destino_divergente_interrompe_antes_das_tabelas(self):
        self.banco.destino[0]["banco"] = "outro"
        with self.assertRaises(cli.DestinoDivergente):
            self.relatorio()
        self.assertEqual(len(self.banco.sql), 1)

    def test_outro_servidor_com_mesmo_nome_de_banco_e_recusado(self):
        self.banco.destino[0]["versao"] = "8.0.36 MySQL"
        with self.assertRaises(cli.ServidorIncompativel):
            self.relatorio()
        self.assertEqual(len(self.banco.sql), 1)

    def test_limite_nao_publica_auditoria_incompleta(self):
        self.banco.precos *= cli.LIMITE + 1
        codigo, _, _ = self.executar(return_value=self.banco)
        self.assertEqual(codigo, 2)
        self.assertFalse(self.saida.exists())
        self.assertEqual(self.banco.fechamentos, 1)

    def test_hash_identifica_bytes_exatos(self):
        _, fonte = cli.carregar(self.diesel, "diesel")
        self.assertEqual(fonte["sha256"], hashlib.sha256(self.diesel.read_bytes()).hexdigest())

    def test_json_duplicado_nan_e_id_booleano_recusados_antes_da_conexao(self):
        for bruto in ('[{"posto_id":1,"posto_id":2}]', '[{"valor":NaN}]',
                      '[{"posto_id":true,"mapbox_id":"osm:node:10"}]'):
            with self.subTest(bruto=bruto):
                self.diesel.write_text(bruto)
                codigo, _, conectar = self.executar(return_value=self.banco)
                self.assertEqual(codigo, 2)
                conectar.assert_not_called()

    def test_identificador_produto_e_valor_invalidos_recusados(self):
        original = json.loads(self.diesel.read_text())
        for campo, valor in (("mapbox_id", "x' OR 1=1"), ("combustivel_codigo", "etanol"),
                             ("valor", True), ("valor", -1), ("valor", 7.081)):
            with self.subTest(campo=campo, valor=valor):
                dados = copy.deepcopy(original)
                dados[0][campo] = valor
                self.diesel.write_text(json.dumps(dados))
                with self.assertRaises(ValueError):
                    cli.carregar(self.diesel, "diesel")

    def test_cli_solicita_leitura_e_fecha_sem_commit(self):
        codigo, resumo, conectar = self.executar(return_value=self.banco)
        self.assertEqual(codigo, 0)
        self.assertEqual(resumo["status"], "ok")
        conectar.assert_called_once_with(read_only=True, time_zone="+00:00")
        self.assertEqual((self.banco.rollbacks, self.banco.fechamentos, self.banco.commits), (1, 1, 0))
        dados = json.loads(self.saida.read_text(encoding="utf-8"))
        self.assertEqual(dados["precos"][0]["preco"], "7.08")

    def test_saida_existente_nao_e_sobrescrita_nem_abre_conexao(self):
        self.saida.write_text("preservar")
        codigo, _, conectar = self.executar(return_value=self.banco)
        self.assertEqual(codigo, 2)
        self.assertEqual(self.saida.read_text(), "preservar")
        conectar.assert_not_called()

    def test_falha_de_conexao_nao_expoe_detalhes(self):
        codigo, resumo, _ = self.executar(side_effect=RuntimeError("senha-sintetica-privada"))
        self.assertEqual(codigo, 2)
        self.assertNotIn("senha-sintetica-privada", json.dumps(resumo))
        self.assertFalse(self.saida.exists())

    def test_falha_da_consulta_fecha_conexao_sem_publicar(self):
        self.banco.falhar = True
        codigo, resumo, _ = self.executar(return_value=self.banco)
        self.assertEqual(codigo, 2)
        self.assertEqual(self.banco.fechamentos, 1)
        self.assertFalse(self.saida.exists())
        self.assertNotIn("detalhe-privado-sintetico", json.dumps(resumo))

    def test_falha_no_rollback_ainda_fecha_e_nao_publica(self):
        self.banco.falhar_rollback = True
        codigo, _, _ = self.executar(return_value=self.banco)
        self.assertEqual(codigo, 2)
        self.assertEqual(self.banco.fechamentos, 1)
        self.assertFalse(self.saida.exists())

    def test_barreira_recusa_comando_de_escrita(self):
        with self.assertRaises(ValueError):
            cli.ler(self.banco, "UPDATE postos SET nome='x'")
        self.assertEqual(self.banco.sql, [])


if __name__ == "__main__":
    unittest.main()