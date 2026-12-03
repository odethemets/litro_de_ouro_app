"""Rotas/JWT/Karma reais, SQLite com cascatas; sem acesso a banco externo.

FOR UPDATE é removido só pelo adaptador SQLite. Estes testes verificam SQL,
efeitos transacionais e cascatas, não concorrência de locks MySQL/TiDB.
"""
import os
import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt
from flask import Flask
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.rotas import conta, votos

SEGREDO = "segredo-sintetico-somente-deste-teste-isolado"


class Cursor:
    def __init__(self, banco):
        self.banco = banco
        self.cursor = banco.sql.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cursor.close()

    def execute(self, sql, parametros=()):
        self.banco.comandos.append(sql)
        if "SELECT id FROM usuarios" in sql and "FOR UPDATE" in sql:
            self.banco.locks.append(parametros[0])
        if self.banco.falhar_exclusao and "DELETE FROM usuarios" in sql:
            raise RuntimeError("falha-sintetica-na-exclusao")
        self.cursor.execute(sql.replace("FOR UPDATE", "").replace("%s", "?"), parametros)

    def fetchone(self):
        row = self.cursor.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(row) for row in self.cursor.fetchall()]

    @property
    def lastrowid(self):
        return self.cursor.lastrowid


class Banco:
    def __init__(self):
        self.sql = sqlite3.connect(":memory:")
        self.sql.row_factory = sqlite3.Row
        self.sql.create_function("UTC_TIMESTAMP", 0, lambda: "2026-12-02 12:00:00")
        self.sql.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE usuarios(id INTEGER PRIMARY KEY, nome TEXT, email TEXT, senha TEXT,
                falhas_login INTEGER DEFAULT 0, login_bloqueado_ate TEXT,
                versao_token INTEGER DEFAULT 0, karma INTEGER DEFAULT 10);
            CREATE TABLE registos_preco(id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL
                REFERENCES usuarios(id) ON DELETE CASCADE, confianca_score INTEGER DEFAULT 1);
            CREATE TABLE votos_registos(id INTEGER PRIMARY KEY AUTOINCREMENT,
                registo_id INTEGER NOT NULL REFERENCES registos_preco(id) ON DELETE CASCADE,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                tipo_voto TEXT, UNIQUE(usuario_id,registo_id));
            CREATE TABLE historico_karma(id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL
                REFERENCES usuarios(id) ON DELETE CASCADE, origem TEXT, motivo TEXT,
                pontos INTEGER, saldo_apos INTEGER, registo_id INTEGER
                REFERENCES registos_preco(id) ON DELETE SET NULL, criado_em TEXT,
                UNIQUE(usuario_id,origem));
            CREATE TABLE postos_combustiveis(id INTEGER PRIMARY KEY,
                manual_atualizado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL);
        """)
        for ident in (7, 9, 11):
            self.sql.execute("INSERT INTO usuarios(id,nome,email,senha) VALUES(?,?,?,?)",
                (ident, "Conta simulada", f"conta{ident}@example.invalid", generate_password_hash("senha-simulada")))
        self.sql.executescript("""
            INSERT INTO registos_preco VALUES(99,7,1),(101,11,1);
            INSERT INTO postos_combustiveis VALUES(1,9);
        """)
        self.comandos = []
        self.locks = []
        self.falhar_exclusao = False

    def cursor(self):
        return Cursor(self)

    def commit(self):
        self.sql.commit()

    def rollback(self):
        self.sql.rollback()

    def close(self):
        pass  # Conexão privada compartilhada só durante um caso de teste.


class ExclusaoTests(unittest.TestCase):
    def setUp(self):
        self.banco = Banco()
        self.addCleanup(self.banco.sql.close)
        self.app = Flask("exclusao-local")
        self.app.config.update(TESTING=True, SECRET_KEY=SEGREDO)
        self.app.logger.disabled = True
        self.app.register_blueprint(conta.conta_bp, url_prefix="/conta")
        self.app.register_blueprint(votos.votos_bp)
        self.client = self.app.test_client()
        for remendo in (
            patch.dict(os.environ, {"ADMIN_USUARIO_IDS": ""}),
            patch.object(conta, "get_db_connection", return_value=self.banco),
            patch.object(votos, "get_db_connection", return_value=self.banco),
            patch("app.utils.decorator.get_db_connection", return_value=self.banco),
        ):
            remendo.start()
            self.addCleanup(remendo.stop)

    def headers(self, usuario=9):
        token = jwt.encode({"usuario_id": usuario, "ver": 0,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, SEGREDO, algorithm="HS256")
        return {"Authorization": "Bearer " + token}

    def votar(self, voto="positivo", registro=99):
        r = self.client.post(f"/precos/{registro}/votar", json={"voto": voto}, headers=self.headers())
        self.assertEqual(r.status_code, 200, r.get_json())

    def apagar(self, senha="senha-simulada"):
        return self.client.delete("/conta", json={"confirmacao": "APAGAR", "senha": senha}, headers=self.headers())

    def conferir_saldo(self, usuario=7, registro=99, karma=10, confianca=1):
        self.assertEqual(self.banco.sql.execute("SELECT karma FROM usuarios WHERE id=?", (usuario,)).fetchone()[0], karma)
        self.assertEqual(self.banco.sql.execute("SELECT confianca_score FROM registos_preco WHERE id=?", (registro,)).fetchone()[0], confianca)

    def test_excluir_votante_positivo_estorna_confianca_e_karma(self):
        self.votar()
        self.conferir_saldo(karma=12, confianca=2)
        self.assertEqual(self.apagar().status_code, 200)
        self.conferir_saldo()
        self.assertIsNone(self.banco.sql.execute("SELECT id FROM usuarios WHERE id=9").fetchone())
        self.assertEqual(self.banco.sql.execute("SELECT COUNT(*) FROM votos_registos").fetchone()[0], 0)
        self.assertEqual(self.banco.sql.execute("SELECT SUM(pontos) FROM historico_karma").fetchone()[0], 0)
        self.assertIsNone(self.banco.sql.execute("SELECT manual_atualizado_por FROM postos_combustiveis").fetchone()[0])

    def test_excluir_votante_negativo_reverte_debito(self):
        self.votar("negativo")
        self.assertEqual(self.apagar().status_code, 200)
        self.conferir_saldo()

    def test_trocas_estornam_somente_efeito_liquido(self):
        for voto in ("positivo", "negativo", "positivo", "negativo"):
            self.votar(voto)
        self.conferir_saldo(karma=8, confianca=0)
        self.assertEqual(self.apagar().status_code, 200)
        self.conferir_saldo()

    def test_multiplos_autores_na_mesma_exclusao(self):
        self.votar()
        self.votar("negativo", 101)
        self.assertEqual(self.apagar().status_code, 200)
        self.conferir_saldo()
        self.conferir_saldo(usuario=11, registro=101)

    def test_senha_errada_nao_remove_votos_nem_efeitos(self):
        self.votar()
        self.assertEqual(self.apagar("errada").status_code, 403)
        self.conferir_saldo(karma=12, confianca=2)
        self.assertEqual(self.banco.sql.execute("SELECT COUNT(*) FROM votos_registos").fetchone()[0], 1)

    def test_falha_final_reverte_conta_votos_karma_e_historico(self):
        self.votar()
        self.banco.falhar_exclusao = True
        self.assertEqual(self.apagar().status_code, 500)
        self.conferir_saldo(karma=12, confianca=2)
        self.assertEqual(self.banco.sql.execute("SELECT COUNT(*) FROM votos_registos").fetchone()[0], 1)
        self.assertEqual(self.banco.sql.execute("SELECT COUNT(*) FROM historico_karma").fetchone()[0], 1)
        self.assertIsNotNone(self.banco.sql.execute("SELECT id FROM usuarios WHERE id=9").fetchone())

    def test_admin_nao_recebe_karma_de_avaliacao(self):
        self.banco.sql.execute("UPDATE usuarios SET karma=0 WHERE id=7")
        self.banco.commit()
        with patch.dict(os.environ, {"ADMIN_USUARIO_IDS": "7"}):
            for voto in ("positivo", "negativo", "positivo"):
                self.votar(voto)
            self.conferir_saldo(karma=0, confianca=2)
            self.assertEqual(self.banco.sql.execute("SELECT COUNT(*) FROM historico_karma").fetchone()[0], 0)
            self.assertEqual(self.apagar().status_code, 200)
            self.conferir_saldo(karma=0)

    def test_estorno_de_credito_antigo_apos_promocao_a_admin(self):
        self.votar()
        with patch.dict(os.environ, {"ADMIN_USUARIO_IDS": "7"}):
            self.assertEqual(self.apagar().status_code, 200)
        self.conferir_saldo()

    def test_voto_bloqueia_as_duas_contas_em_ordem(self):
        self.votar(registro=101)  # Autor 11, eleitor 9: a ordem não é a de chegada.
        self.assertEqual(self.banco.locks, [9, 11])


if __name__ == "__main__":
    unittest.main()
