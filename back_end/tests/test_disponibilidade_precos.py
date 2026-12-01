"""Rotas reais, COALESCE em SQLite e efeitos transacionais simulados; sem rede."""
import copy
from datetime import datetime, timedelta, timezone
import os
import sqlite3
import unittest
from typing import Any, Callable
from unittest.mock import patch

import jwt
from flask import Flask

from app.rotas import precos, postos
from test_precos_lote import Conexao, Cursor


class ConexaoOfertas(Conexao):
    def __init__(self):
        super().__init__()
        self.ofertas_sql = sqlite3.connect(":memory:")
        self.ofertas_sql.row_factory = sqlite3.Row
        self.ofertas_sql.execute("""CREATE TABLE postos_combustiveis(
            posto_id INTEGER, combustivel_codigo TEXT,
            disponivel_manual INTEGER, disponivel_osm INTEGER,
            PRIMARY KEY(posto_id,combustivel_codigo))""")
        self.antes_de_ler: Callable[[], None] | None = None
        self.ao_travar_posto: Callable[[], None] | None = None
        self.snapshot_precos = []

    def begin(self):
        super().begin()
        self.snapshot_precos = copy.deepcopy(self.salvo["precos"])

    def definir(self, codigo, manual, osm):
        self.ofertas_sql.execute("INSERT OR REPLACE INTO postos_combustiveis VALUES(11,?,?,?)",
                                 (codigo, manual, osm))

    def cursor(self):
        return CursorOfertas(self)


class CursorOfertas(Cursor):
    def execute(self, sql, params=()):
        q = " ".join(sql.split()).lower()
        if q.startswith("select 1 from registos_preco"):
            # Modelo explícito: SELECT comum vê snapshot; locking read vê o
            # commit que ocorreu enquanto a transação esperava pelo posto.
            self.conn.consultas.append((q, params))
            registros = self.conn.salvo["precos"] if "for update" in q else self.conn.snapshot_precos
            existe = params[2] in self.conn.recentes or any(r[2] == params[2] for r in registros)
            self.resposta = {"recente": 1} if existe else None
            return
        if "FROM postos_combustiveis" not in sql:
            super().execute(sql, params)
            if q.startswith("select latitude") and self.conn.ao_travar_posto:
                acao = self.conn.ao_travar_posto
                self.conn.ao_travar_posto = None
                acao()
            return
        self.conn.consultas.append((" ".join(sql.split()).lower(), params))
        if self.conn.antes_de_ler:
            acao = self.conn.antes_de_ler
            self.conn.antes_de_ler = None
            acao()
        row = self.conn.ofertas_sql.execute(
            sql.replace("%s", "?").replace("FOR UPDATE", ""), params,
        ).fetchone()
        self.resposta = dict(row) if row else None


class DisponibilidadePrecosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Flask(__name__)
        cls.app.config.update(TESTING=True, SECRET_KEY="segredo-sintetico-exclusivo-dos-testes-bloco-4")
        cls.app.register_blueprint(precos.precos_bp, url_prefix="/precos")
        cls.app.register_blueprint(postos.postos_bp, url_prefix="/postos")
        cls.token = jwt.encode(dict(usuario_id=7, ver=0,
            exp=datetime.now(timezone.utc) + timedelta(minutes=10)),
            cls.app.config["SECRET_KEY"], algorithm="HS256")

    def setUp(self):
        self.novo_banco()
        for remendo in (
            patch.dict(os.environ, {"ADMIN_USUARIO_IDS": ""}),
            patch.object(precos, "COOLDOWN_MINUTOS", 15),
            patch.object(precos, "get_db_connection", side_effect=lambda: self.conn),
            patch("app.utils.decorator.get_db_connection", side_effect=Conexao),
        ):
            remendo.start()
            self.addCleanup(remendo.stop)
        self.client = self.app.test_client()

    def novo_banco(self):
        self.conn = ConexaoOfertas()
        self.addCleanup(self.conn.ofertas_sql.close)

    def enviar(self, rota="/precos", admin=False, extra=None):
        dados: dict[str, Any] = dict(posto_id=11, tipo_combustivel="Gasolina Comum", preco="6.19")
        if rota.endswith("/lote"):
            dados = dict(posto_id=11, itens=[
                dict(tipo_combustivel="Gasolina Comum", preco="6.19"),
                dict(tipo_combustivel="Etanol", preco="4.29"),
            ])
        if not admin:
            dados.update(latitude=-7.115, longitude=-34.861, precisao_m=10, simulada=False)
        dados.update(extra or {})
        with patch.dict(os.environ, {"ADMIN_USUARIO_IDS": "7" if admin else ""}):
            return self.client.post(rota, json=dados, headers={"Authorization": "Bearer " + self.token})

    def sem_efeitos(self):
        self.assertEqual(self.conn.salvo, dict(precos=[], karma=0, historico=[], eventos=[]))
        self.assertEqual(self.conn.trabalho, self.conn.salvo)
        self.assertEqual(self.conn.commits, 0)

    def test_individual_e_alias_recusam_negativa_sem_efeitos(self):
        for rota in ("/precos", "/postos/11/precos"):
            with self.subTest(rota=rota):
                self.novo_banco()
                self.conn.definir("gasolina_comum", 0, 1)
                r = self.enviar(rota)
                self.assertEqual(r.status_code, 409)
                self.assertEqual(r.get_json()["codigo"], "PRODUTO_INDISPONIVEL")
                self.assertIn("Gasolina Comum", r.get_json()["error"])
                self.sem_efeitos()

    def test_lote_recusa_todos_se_segundo_produto_indisponivel(self):
        self.conn.definir("gasolina_comum", 1, None)
        self.conn.definir("etanol", 0, 1)
        r = self.enviar("/precos/lote")
        self.assertEqual(r.status_code, 409)
        self.assertIn("Etanol", r.get_json()["error"])
        self.sem_efeitos()
        self.assertEqual(self.conn.rollbacks, 1)
        self.assertFalse(any(q.startswith("insert") for q, _ in self.conn.consultas))

    def test_prioridade_manual_e_triestado_em_sql(self):
        for manual, osm, status in ((0, 1, 409), (1, 0, 201),
                                    (None, 0, 409), (None, 1, 201), (None, None, 201)):
            with self.subTest(manual=manual, osm=osm):
                self.novo_banco()
                self.conn.definir("gasolina_comum", manual, osm)
                self.assertEqual(self.enviar().status_code, status)
                if status == 409:
                    self.sem_efeitos()
                else:
                    self.assertEqual(len(self.conn.salvo["precos"]), 1)
                    self.assertEqual(self.conn.salvo["karma"], 5)
                    self.assertEqual(len(self.conn.salvo["eventos"]), 1)
                    atual = self.conn.ofertas_sql.execute("SELECT disponivel_manual,disponivel_osm FROM postos_combustiveis").fetchone()
                    self.assertEqual(tuple(atual), (manual, osm))

    def test_relacao_ausente_nao_confirma_oferta_nem_bloqueia_liquido(self):
        self.assertEqual(self.enviar().status_code, 201)
        self.assertEqual(self.conn.ofertas_sql.execute("SELECT COUNT(*) FROM postos_combustiveis").fetchone()[0], 0)

    def test_admin_respeita_negativa_nas_tres_rotas(self):
        for rota in ("/precos", "/postos/11/precos", "/precos/lote"):
            with self.subTest(rota=rota):
                self.novo_banco()
                self.conn.definir("gasolina_comum", 0, 1)
                self.assertEqual(self.enviar(rota, admin=True).status_code, 409)
                self.sem_efeitos()

    def test_admin_disponivel_sem_gps_e_sem_karma(self):
        for rota, quantidade in (("/precos", 1), ("/precos/lote", 2)):
            with self.subTest(rota=rota):
                self.novo_banco()
                self.conn.definir("gasolina_comum", 1, 0)
                with patch("services.precos_lote.validar_proximidade", side_effect=AssertionError("GPS indevido")):
                    r = self.enviar(rota, admin=True)
                self.assertEqual(r.status_code, 201)
                self.assertTrue(r.get_json()["administrativo"])
                self.assertEqual(r.get_json()["karma_ganho"], 0)
                self.assertEqual(len(self.conn.salvo["precos"]), quantidade)
                self.assertEqual(self.conn.salvo["karma"], 0)
                self.assertEqual(self.conn.salvo["historico"], [])
                self.assertEqual(len(self.conn.salvo["eventos"]), quantidade)

    def test_campos_do_cliente_nao_superam_negativa_do_banco(self):
        self.conn.definir("gasolina_comum", 0, 1)
        self.assertEqual(self.enviar(extra=dict(disponivel=True, disponivel_manual=True,
            administrativo=True, combustiveis=[dict(codigo="gasolina_comum", disponivel=True)])).status_code, 409)
        self.sem_efeitos()

    def test_tipo_e_recarga_convencional_desconhecida_sao_preservados(self):
        self.assertEqual(self.enviar(extra=dict(tipo_combustivel="Recarga Elétrica (kWh)")).status_code, 400)
        self.sem_efeitos()
        assert self.conn.posto is not None
        self.conn.posto["tipo_posto"] = "Eletroposto"
        self.assertEqual(self.enviar().status_code, 400)
        self.sem_efeitos()
        self.assertEqual(self.enviar(extra=dict(tipo_combustivel="Recarga Elétrica (kWh)")).status_code, 201)

    def test_mudanca_antes_da_leitura_da_oferta_e_revalidada(self):
        self.conn.definir("gasolina_comum", None, 1)
        self.conn.antes_de_ler = lambda: self.conn.definir("gasolina_comum", 0, 1)
        self.assertEqual(self.enviar().status_code, 409)
        self.sem_efeitos()

    def test_reenvio_confirmado_apos_mudanca_preserva_resultado_anterior(self):
        self.assertEqual(self.enviar("/precos/lote").status_code, 201)
        antes = copy.deepcopy(self.conn.salvo)
        self.conn.definir("etanol", 0, 1)
        self.conn.definir("gasolina_comum", 0, 1)
        r = self.enviar("/precos/lote")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.get_json()["codigo"], "REGISTRO_RECENTE")
        self.assertEqual(self.conn.salvo, antes)
        self.assertEqual(self.conn.commits, 1)

    def test_falha_de_escrita_reverte_efeitos_do_lote(self):
        self.conn.falhar_no_insert = 2
        self.assertEqual(self.enviar("/precos/lote").status_code, 500)
        self.sem_efeitos()

    def test_registro_recente_do_segundo_item_e_reconhecido_antes_da_primeira_oferta(self):
        self.assertEqual(self.enviar(extra=dict(tipo_combustivel="Etanol", preco="4.29")).status_code, 201)
        antes = copy.deepcopy(self.conn.salvo)
        self.conn.definir("gasolina_comum", 0, 1)
        r = self.enviar("/precos/lote")
        self.assertEqual(r.status_code, 429)
        self.assertIn("Etanol", r.get_json()["error"])
        self.assertEqual(self.conn.salvo, antes)
        self.assertEqual(self.conn.commits, 1)

    def test_commit_incerto_nao_afirma_ausencia_de_gravacao(self):
        self.conn.commit_incerto = True
        r = self.enviar("/precos/lote")
        self.assertEqual(r.status_code, 500)
        self.assertIn("Confira sua atividade", r.get_json()["error"])
        self.assertEqual(len(self.conn.salvo["precos"]), 2)
        self.assertEqual(self.conn.salvo["karma"], 10)
        self.assertEqual(len(self.conn.salvo["eventos"]), 2)

    def test_cooldown_rele_commit_apos_espera_pelo_lock(self):
        def outro_envio_confirmou():
            self.conn.salvo = dict(
                precos=[(11, 7, "Gasolina Comum", "6.19", None)],
                karma=5, historico=[(7, "preco:100", 5)], eventos=[(100, None)],
            )
            self.conn.trabalho = copy.deepcopy(self.conn.salvo)
        self.conn.ao_travar_posto = outro_envio_confirmou
        r = self.enviar()
        self.assertEqual(r.status_code, 429)
        self.assertEqual(len(self.conn.salvo["precos"]), 1)
        self.assertEqual(self.conn.salvo["karma"], 5)
        self.assertEqual(len(self.conn.salvo["eventos"]), 1)
        self.assertEqual(self.conn.commits, 0)


if __name__ == "__main__":
    unittest.main()
