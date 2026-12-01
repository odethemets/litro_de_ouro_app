
"""Contrato novo: catálogo validado e nenhuma média como preço observado."""
import contextlib
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
import re
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch

from pymysql.err import MySQLError, OperationalError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import importar_catalogo_eletropostos as cli
from scripts import importar_diesel_medio_seed, importar_eletropostos_seed


class Banco:
    def __init__(self):
        self.salvo: dict[str, Any] = dict(postos={}, ofertas={})
        self.trabalho = copy.deepcopy(self.salvo)
        self.sql = []
        self.lastrowid = 0
        self.rows: list[dict[str, Any]] = []
        self.commits = self.rollbacks = self.fechamentos = 0
        self.banco, self.versao = "ensaio", "TiDB simulado"
        self.engine, self.unico, self.verificado = "InnoDB", True, 1
        self.unidade = "kWh"
        self.falhar_insert = self.commit_incerto = False

    def begin(self):
        self.trabalho = copy.deepcopy(self.salvo)

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def fetchall(self):
        return copy.deepcopy(self.rows)

    def fetchone(self):
        return copy.deepcopy(self.rows[0]) if self.rows else None

    def execute(self, sql, params=()):
        q = " ".join(sql.split())
        self.sql.append((q, params))
        self.rows = []
        for proibido in ("registos_preco", "historico_karma", "eventos_preco", "UPDATE ", "DELETE ", "CREATE ", "ALTER "):
            if proibido in q:
                raise AssertionError("SQL fora do contrato de catálogo.")
        if q.startswith("SELECT DATABASE()"):
            self.rows = [dict(banco=self.banco, versao=self.versao)]
        elif "information_schema.TABLES" in q:
            self.rows = [dict(TABLE_NAME=t, ENGINE=self.engine) for t in ("postos", "postos_combustiveis", "usuarios")]
        elif "information_schema.STATISTICS" in q:
            self.rows = [dict(INDEX_NAME="uq_chave", NON_UNIQUE=0, COLUMN_NAME="mapbox_id", SEQ_IN_INDEX=1)] if self.unico else []
        elif "FROM combustiveis" in q:
            self.rows = [dict(unidade=self.unidade)]
        elif "FROM usuarios" in q:
            self.rows = [dict(id=params[0], email_verificado=self.verificado)]
        elif "FROM postos WHERE" in q:
            self.rows = [p for p in self.trabalho["postos"].values() if p["mapbox_id"] == params[0]]
        elif "FROM postos_combustiveis" in q:
            oferta = self.trabalho["ofertas"].get(params[0])
            self.rows = [oferta] if oferta else []
        elif q.startswith("INSERT INTO postos ("):
            campos = q.split("(", 1)[1].split(")", 1)[0].split(",")
            assert "id" not in campos
            if self.falhar_insert and self.trabalho["postos"]:
                raise RuntimeError("falha-sintetica")
            self.lastrowid = max([1000, *self.trabalho["postos"]]) + 1
            self.trabalho["postos"][self.lastrowid] = dict(zip(campos, params), id=self.lastrowid)
        elif q.startswith("INSERT INTO postos_combustiveis"):
            self.trabalho["ofertas"][params[0]] = dict(posto_id=params[0], combustivel_codigo="recarga_eletrica",
                disponivel_osm=None, disponivel_manual=1, manual_atualizado_por=params[1],
                manual_atualizado_em=datetime(2026, 12, 1))
        else:
            raise AssertionError("SQL inesperado.")

    def commit(self):
        self.commits += 1
        self.salvo = copy.deepcopy(self.trabalho)
        if self.commit_incerto:
            raise RuntimeError("resposta-sintetica-perdida")

    def rollback(self):
        self.rollbacks += 1
        self.trabalho = copy.deepcopy(self.salvo)

    def close(self):
        self.fechamentos += 1


class ImportadoresSeedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fonte, self.plano = self.root / "fonte.json", self.root / "plano.json"
        self.backup, self.relatorio = self.root / "antes.json", self.root / "depois.json"
        self.dados = [dict(id=56, mapbox_id="manual:eletroposto:teste", nome="Estação de teste",
            endereco="Rua de teste, 1", bairro="Centro", cidade="João Pessoa", uf="PB",
            latitude=-7.12, longitude=-34.88, horario_funcionamento="24 horas", tipo_posto="Eletroposto",
            marca="Rede de teste", oferta=dict(combustivel_codigo="recarga_eletrica", disponivel_manual=1,
            disponivel_osm=None), referencia_kwh=2.15)]
        self.atualizar_fonte()
        self.db = Banco()
        self.patch_abrir = patch.object(cli, "abrir", return_value=(self.db, "servidor-sintetico"))
        self.abrir = self.patch_abrir.start()
        self.addCleanup(self.patch_abrir.stop)

    def test_metadado_textual_tidb_preserva_exigencia_de_unicidade(self):
        executar_original = self.db.execute

        for numero, (valor, codigo_esperado) in enumerate(
            ((0, 0), ("0", 0), (1, 2), ("1", 2))
        ):
            with self.subTest(non_unique=valor):
                self.plano = self.root / f"plano-indice-{numero}.json"

                def executar_sql(sql, params=()):
                    executar_original(sql, params)
                    if "information_schema.STATISTICS" in sql:
                        for linha in self.db.rows:
                            linha["NON_UNIQUE"] = valor

                with patch.object(
                    self.db,
                    "execute",
                    side_effect=executar_sql,
                ):
                    codigo, _ = self.executar()

                self.assertEqual(codigo, codigo_esperado)
                self.assertEqual(
                    self.plano.exists(),
                    codigo_esperado == 0,
                )
                self.assertEqual(self.db.commits, 0)

    def test_colunas_conferidas_contra_schema_e_migracoes(self):
        """Usa DDL do projeto como contrato independente do mock/importador."""
        schema = (ROOT / "docker/schema_base.sql").read_text(encoding="utf-8")
        bloco = re.search(r"CREATE TABLE postos\s*\((.*?)\) ENGINE", schema, re.S)
        self.assertIsNotNone(bloco)
        assert bloco is not None
        colunas = set(re.findall(
            r"(?:^|,)\s*`?(\w+)`?\s+(?:INT|VARCHAR|DECIMAL|ENUM)\b",
            bloco[1], re.I,
        ))
        for arquivo in sorted((ROOT / "migrations").glob("*.sql")):
            ddl = arquivo.read_text(encoding="utf-8")
            for alteracao in re.findall(r"ALTER TABLE `?postos`?\s+(.*?);", ddl, re.S | re.I):
                colunas.update(re.findall(r"ADD COLUMN `?(\w+)`?", alteracao, re.I))
                self.assertNotRegex(alteracao, r"(?i)(?:DROP|MODIFY|CHANGE)\s+(?:COLUMN\s+)?`?horario_funcionamento\b")
        self.assertLessEqual(set(cli.COLUNAS), colunas)
        self.assertRegex(bloco[1], r"horario_funcionamento\s+VARCHAR\(50\)")
        self.assertIn("horario_funcionamento", cli.COLUNAS)
        self.assertNotIn("horario", cli.COLUNAS)
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        for sql, _ in self.db.sql:
            if "FROM postos WHERE" in sql or sql.startswith("INSERT INTO postos ("):
                self.assertIn("horario_funcionamento", sql)
                self.assertNotRegex(sql, r"\bhorario\b")

    def test_horarios_aprovados_preservam_original_e_intervalos(self):
        horarios = (
            ("Segunda a sábado das 10h às 22h; domingo das 11h30 às 22h",
             "Seg a sáb 10h-22h; dom 11h30-22h"),
            ("Segunda a sábado das 10h às 22h; domingo das 12h às 22h",
             "Seg a sáb 10h-22h; dom 12h-22h"),
        )
        self.dados = [{**self.dados[0], "mapbox_id": f"manual:eletroposto:horario-{i}",
                       "horario": original} for i, (original, _) in enumerate(horarios)]
        self.atualizar_fonte()
        self.previa()
        plano = json.loads(self.plano.read_text(encoding="utf-8"))["plano"]
        for item, (original, abreviado) in zip(plano["itens"], horarios):
            self.assertEqual(item["horario_fonte_original"], original)
            self.assertEqual(item["dados"]["horario_funcionamento"], abreviado)
            self.assertLessEqual(len(abreviado), 50)
            self.assertNotIn("horario_fonte_original", item["dados"])
        self.assertEqual(self.executar(True)[0], 0)
        for posto, (_, abreviado) in zip(self.db.salvo["postos"].values(), horarios):
            self.assertEqual(posto["horario_funcionamento"], abreviado)
            self.assertNotIn("horario_fonte_original", posto)

    def test_horario_longo_nao_aprovado_recusa_sem_cortar(self):
        self.dados[0]["horario"] = "Horário não aprovado " + "x" * 51
        self.atualizar_fonte()
        codigo, resultado = self.executar()
        self.assertEqual(codigo, 2)
        self.assertIn("50 caracteres", resultado["orientacao"])
        self.assertIsNone(resultado["codigo_mysql"])
        self.abrir.assert_not_called()

    def test_horario_no_limite_preserva_texto_e_original(self):
        original = "a" * 50
        self.dados[0]["horario"] = original
        self.atualizar_fonte()
        self.previa()
        item = json.loads(self.plano.read_text(encoding="utf-8"))["plano"]["itens"][0]
        self.assertEqual(item["dados"]["horario_funcionamento"], original)
        self.assertEqual(item["horario_fonte_original"], original)

    def test_horario_vazio_nao_e_substituido_silenciosamente(self):
        self.dados[0]["horario"] = ""
        self.atualizar_fonte()
        self.assertEqual(self.executar()[0], 2)
        self.abrir.assert_not_called()

    def test_erro_mysql_expoe_so_codigo_numerico(self):
        for numero in (1045, 1054, 2003):
            with self.subTest(codigo=numero):
                self.abrir.side_effect = OperationalError(numero, "senha-host-privados")
                codigo, resultado = self.executar()
                self.assertEqual(codigo, 2)
                self.assertEqual(resultado["codigo_mysql"], numero)
                self.assertEqual(resultado["etapa"], "conectar_e_conferir")
                self.assertEqual(resultado["erro_tipo"], "OperationalError")
                self.assertFalse(resultado["commit_tentado"])
                self.assertFalse(resultado["commit_confirmado"])
                self.assertNotIn("senha-host-privados", json.dumps(resultado))

    def test_codigo_mysql_nulo_sem_inteiro_ou_sem_driver(self):
        for erro in (MySQLError(), OperationalError("1045", "privado"), RuntimeError(1045, "privado")):
            with self.subTest(erro=type(erro).__name__, args=erro.args[:1]):
                self.abrir.side_effect = erro
                codigo, resultado = self.executar()
                self.assertEqual(codigo, 2)
                self.assertIsNone(resultado["codigo_mysql"])
                self.assertNotIn("privado", json.dumps(resultado))

    def test_indice_composto_nao_substitui_unicidade_da_chave(self):
        executar_original = self.db.execute

        def executar_sql(sql, params=()):
            executar_original(sql, params)
            if "information_schema.STATISTICS" in sql:
                self.db.rows.append(dict(INDEX_NAME="uq_chave", NON_UNIQUE=0,
                                         COLUMN_NAME="nome", SEQ_IN_INDEX=2))

        with patch.object(self.db, "execute", side_effect=executar_sql):
            self.assertEqual(self.executar()[0], 2)
        self.assertFalse(self.plano.exists())
        self.assertEqual(self.db.commits, 0)

    def atualizar_fonte(self):
        self.fonte.write_text(json.dumps(self.dados, ensure_ascii=False), encoding="utf-8")

    def executar(self, aplicar=False, extra=()):
        args = ["--arquivo", str(self.fonte), "--banco", "ensaio", "--admin-id", "7", "--plano", str(self.plano)]
        if aplicar:
            digest = hashlib.sha256(self.plano.read_bytes()).hexdigest()
            args += ["--aplicar", "--sha256", digest, "--backup", str(self.backup), "--relatorio", str(self.relatorio)]
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = cli.main([*args, *extra])
        return codigo, json.loads(saida.getvalue())

    def previa(self):
        self.assertEqual(self.executar()[0], 0)

    def test_previa_nao_grava_e_preserva_referencia_fora_do_preco(self):
        self.previa()
        p = json.loads(self.plano.read_text(encoding="utf-8"))
        self.assertEqual(p["plano"]["itens"][0]["referencia_nao_aplicada"], "2.15")
        self.assertEqual(self.db.salvo["postos"], {})
        self.assertEqual(self.db.commits, 0)
        self.assertTrue(all(q.startswith("SELECT ") for q, _ in self.db.sql))

    def test_insercao_usa_id_gerado_backup_e_nenhum_preco(self):
        self.previa()
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 0)
        self.assertEqual(r["precos_inseridos"], 0)
        self.assertEqual(list(self.db.salvo["postos"]), [1001])
        self.assertTrue(self.backup.exists())
        self.assertTrue(self.relatorio.exists())
        self.assertEqual(self.db.salvo["ofertas"][1001]["disponivel_manual"], 1)

    def test_colisao_com_id_do_seed_nao_altera_outro_posto(self):
        self.db.salvo["postos"][56] = dict(id=56, mapbox_id="osm:node:123", nome="Posto preservado")
        self.db.begin()
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.assertEqual(self.db.salvo["postos"][56]["nome"], "Posto preservado")

    def test_reexecucao_com_nova_previa_nao_duplica(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.plano = self.root / "plano2.json"
        self.backup, self.relatorio = self.root / "antes2.json", self.root / "depois2.json"
        self.previa()
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 0)
        self.assertEqual(r["postos_inseridos"], 0)
        self.assertEqual(r["ofertas_inseridas"], 0)
        self.assertEqual(len(self.db.salvo["postos"]), 1)

    def test_previa_reconstruida_preserva_coordenadas_float_do_driver(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        for campo in ("latitude", "longitude"):
            self.db.salvo["postos"][1001][campo] = float(self.db.salvo["postos"][1001][campo])
        self.db.begin()
        self.plano = self.root / "plano2.json"
        self.backup, self.relatorio = self.root / "antes2.json", self.root / "depois2.json"
        self.previa()
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 0)
        self.assertEqual(r["postos_inseridos"], 0)
        self.assertEqual(len(self.db.salvo["postos"]), 1)

    def test_disponibilidade_negativa_existente_e_preservada(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.db.salvo["ofertas"][1001]["disponivel_manual"] = 0
        self.db.begin()
        self.plano = self.root / "plano2.json"
        self.backup, self.relatorio = self.root / "antes2.json", self.root / "depois2.json"
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.assertEqual(self.db.salvo["ofertas"][1001]["disponivel_manual"], 0)

    def test_estacao_existente_divergente_recusa_sobrescrita(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.db.salvo["postos"][1001]["nome"] = "Nome divergente"
        self.db.begin()
        self.plano = self.root / "nova.json"
        self.assertEqual(self.executar()[0], 2)
        self.assertFalse(self.plano.exists())

    def test_mudanca_de_fonte_entre_previa_e_aplicacao_recusa(self):
        self.previa()
        self.dados[0]["nome"] = "Outro nome"
        self.atualizar_fonte()
        self.assertEqual(self.executar(True)[0], 2)
        self.assertEqual(self.db.commits, 0)

    def test_rehash_de_plano_alterado_nao_substitui_reconstrucao(self):
        self.previa()
        p = json.loads(self.plano.read_text(encoding="utf-8"))
        p["plano"]["itens"][0]["dados"]["nome"] = "Fraude sintética"
        self.plano.write_text(json.dumps(p), encoding="utf-8")
        self.assertEqual(self.executar(True)[0], 2)

    def test_falha_no_segundo_insert_reverte_primeiro(self):
        self.dados.append({**self.dados[0], "mapbox_id": "manual:eletroposto:segundo"})
        self.atualizar_fonte()
        self.previa()
        self.db.falhar_insert = True
        self.assertEqual(self.executar(True)[0], 2)
        self.assertEqual(self.db.salvo["postos"], {})
        self.assertEqual(self.db.trabalho["postos"], {})
        self.assertEqual(self.db.commits, 0)

    def test_commit_incerto_nao_alega_reversao(self):
        self.previa()
        self.db.commit_incerto = True
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 2)
        self.assertEqual(r["status"], "resultado_incerto")
        self.assertEqual(len(self.db.salvo["postos"]), 1)
        self.assertNotIn("ROLLBACK", json.dumps(r))

    def test_falha_de_relatorio_apos_commit_preserva_confirmacao(self):
        self.previa()
        real = cli.salvar
        def salvar(caminho, valor):
            if caminho == self.relatorio:
                raise OSError("detalhe-privado")
            return real(caminho, valor)
        with patch.object(cli, "salvar", side_effect=salvar):
            codigo, r = self.executar(True)
        self.assertEqual(codigo, 2)
        self.assertTrue(r["commit_confirmado"])
        self.assertEqual(r["status"], "aplicado_relatorio_pendente")
        self.assertNotIn("detalhe-privado", json.dumps(r))

    def test_backup_existente_bloqueia_antes_da_conexao(self):
        self.previa()
        self.abrir.reset_mock()
        self.backup.write_text("preservar")
        self.assertEqual(self.executar(True)[0], 2)
        self.abrir.assert_not_called()
        self.assertEqual(self.backup.read_text(), "preservar")

    def test_previa_expirada_recusada(self):
        self.previa()
        p = json.loads(self.plano.read_text(encoding="utf-8"))
        p["gerado_em_utc"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        self.plano.write_text(json.dumps(p), encoding="utf-8")
        self.abrir.reset_mock()
        self.assertEqual(self.executar(True)[0], 2)
        self.abrir.assert_not_called()

    def test_destino_engine_indice_unidade_e_conta_conferidos(self):
        for campo, valor in (("banco", "outro"), ("versao", "MySQL"), ("engine", "MyISAM"),
                             ("unico", False), ("unidade", "L"), ("verificado", 0)):
            with self.subTest(campo=campo):
                db = Banco()
                setattr(db, campo, valor)
                self.abrir.return_value = (db, "servidor-sintetico")
                self.assertEqual(self.executar()[0], 2)
                self.assertEqual(db.commits, 0)

    def test_dados_invalidos_recusados_antes_da_conexao(self):
        original = copy.deepcopy(self.dados)
        for campo, valor in (("latitude", True), ("longitude", -999), ("uf", "PE"), ("tipo_posto", "Convencional")):
            with self.subTest(campo=campo):
                self.dados = copy.deepcopy(original)
                self.dados[0][campo] = valor
                self.atualizar_fonte()
                self.abrir.reset_mock()
                self.assertEqual(self.executar()[0], 2)
                self.abrir.assert_not_called()

    def test_hash_errado_e_caminhos_repetidos_recusados(self):
        self.previa()
        self.assertEqual(self.executar(True, ["--sha256", "0" * 64])[0], 2)
        self.backup = self.fonte
        self.assertEqual(self.executar(True)[0], 2)

    def test_identificadores_duplicados_e_json_nan_recusados(self):
        self.dados *= 2
        self.atualizar_fonte()
        self.assertEqual(self.executar()[0], 2)
        self.fonte.write_text('[{"latitude": NaN}]')
        self.assertEqual(self.executar()[0], 2)

    def test_legados_recusam_apply_e_sql_legado_nao_grava(self):
        for modulo in (importar_diesel_medio_seed, importar_eletropostos_seed):
            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                codigo = modulo.main(["--apply"])
            self.assertEqual(codigo, 2)
            self.assertFalse(json.loads(saida.getvalue())["gravacao_habilitada"])
        for nome in ("seed_diesel_medio_joao_pessoa.sql", "seed_eletropostos_joao_pessoa.sql"):
            linhas = (ROOT / "scripts" / nome).read_text().splitlines()
            self.assertTrue(all(not l.strip() or l.lstrip().startswith("--") for l in linhas))

    def test_abrir_recusa_conta_fora_da_lista_antes_da_conexao(self):
        self.patch_abrir.stop()
        config = SimpleNamespace(database="ensaio", host="host-sintetico", port=4000)
        with patch.object(cli, "load_config", return_value=config), patch.dict(os.environ, {"ADMIN_USUARIO_IDS": "9"}), patch.object(cli, "get_db_connection") as conectar:
            with self.assertRaises(cli.RecusaImportacao):
                cli.abrir("ensaio", 7, True)
            conectar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
