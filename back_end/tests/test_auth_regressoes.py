"""Rotas Flask reais com banco e envio de e-mail simulados."""
import sys
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

import jwt
from flask import Flask
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rotas import auth

SEGREDO_TESTE = "chave-sintetica-exclusiva-dos-testes-sem-uso-real"
EMAIL_TESTE = "pessoa@example.invalid"
PEDIDOS = {
    "login": {"email": EMAIL_TESTE, "senha": "senha-sintetica"},
    "confirmar-email": {"email": EMAIL_TESTE, "codigo": "123456"},
    "recuperar-senha": {"email": EMAIL_TESTE},
    "redefinir-senha": {
        "email": EMAIL_TESTE, "codigo": "123456", "nova_senha": "senha-sintetica",
    },
    "cadastro": {
        "nome": "Pessoa Sintética", "email": EMAIL_TESTE, "senha": "senha-sintetica",
    },
    "reenviar-codigo": {"email": EMAIL_TESTE},
}


class AuthRegressoesTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask("auth_regressoes")
        self.app.config.update(TESTING=True, SECRET_KEY=SEGREDO_TESTE)
        self.app.logger.disabled = True
        self.app.register_blueprint(auth.auth_bp, url_prefix="/auth")
        self.client = self.app.test_client()
        remendo = patch.object(auth, "enviar_email_codigo", return_value=True)
        self.email = remendo.start()
        self.addCleanup(remendo.stop)

    def conferir_falha_conexao(self, rota):
        with patch.object(
            auth, "get_db_connection",
            side_effect=ConnectionError("detalhe-privado-sintetico"),
        ):
            resposta = self.client.post("/auth/" + rota, json=PEDIDOS[rota])
        self.assertEqual(resposta.status_code, 500)
        self.assertTrue(resposta.is_json)
        self.assertIsInstance(resposta.get_json().get("error"), str)
        self.assertNotIn("detalhe-privado-sintetico", resposta.get_data(as_text=True))
        self.email.assert_not_called()

    def test_login_falha_conexao_retorna_json(self):
        self.conferir_falha_conexao("login")

    def test_confirmar_email_falha_conexao_retorna_json(self):
        self.conferir_falha_conexao("confirmar-email")

    def test_recuperar_senha_falha_conexao_retorna_json(self):
        self.conferir_falha_conexao("recuperar-senha")

    def test_redefinir_senha_falha_conexao_retorna_json(self):
        self.conferir_falha_conexao("redefinir-senha")

    def test_cadastro_falha_conexao_retorna_json(self):
        self.conferir_falha_conexao("cadastro")

    def test_reenviar_codigo_falha_conexao_retorna_json(self):
        self.conferir_falha_conexao("reenviar-codigo")

    def test_falha_do_hash_antes_da_conexao_tambem_retorna_json(self):
        with (
            patch.object(auth, "generate_password_hash", side_effect=RuntimeError),
            patch.object(auth, "get_db_connection") as conectar,
        ):
            r = self.client.post("/auth/redefinir-senha", json=PEDIDOS["redefinir-senha"])
        self.assertEqual(r.status_code, 500)
        self.assertTrue(r.is_json)
        conectar.assert_not_called()

    def test_json_invalido_recusado_antes_da_conexao(self):
        with patch.object(auth, "get_db_connection") as conectar:
            for rota in PEDIDOS:
                with self.subTest(rota=rota):
                    r = self.client.post("/auth/" + rota, json={})
                    self.assertEqual(r.status_code, 400)
                    self.assertTrue(r.is_json)
        conectar.assert_not_called()

    def conexao(self, usuario):
        conn = MagicMock()
        conn.open = True
        conn.cursor.return_value.__enter__.return_value.fetchone.return_value = usuario
        return conn

    def test_login_valido_preserva_token_versao_e_fechamento(self):
        usuario = {
            "id": 7, "senha": generate_password_hash("senha-sintetica"),
            "email_verificado": 1, "versao_token": 3,
            "falhas_login": 0, "login_bloqueado_ate": None,
        }
        conn = self.conexao(usuario)
        with patch.object(auth, "get_db_connection", return_value=conn):
            r = self.client.post("/auth/login", json=PEDIDOS["login"])
        self.assertEqual(r.status_code, 200)
        dados = jwt.decode(r.get_json()["token"], SEGREDO_TESTE, algorithms=["HS256"])
        self.assertEqual(dados["usuario_id"], 7)
        self.assertEqual(dados["ver"], 3)
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    def test_login_inexistente_preserva_recusa_e_fecha_conexao(self):
        conn = self.conexao(None)
        with patch.object(auth, "get_db_connection", return_value=conn):
            r = self.client.post("/auth/login", json=PEDIDOS["login"])
        self.assertEqual(r.status_code, 401)
        conn.close.assert_called_once()

    def test_cadastro_duplicado_nao_envia_email(self):
        conn = self.conexao({"id": 7})
        with patch.object(auth, "get_db_connection", return_value=conn):
            r = self.client.post("/auth/cadastro", json=PEDIDOS["cadastro"])
        self.assertEqual(r.status_code, 400)
        self.email.assert_not_called()
        conn.commit.assert_not_called()
        conn.close.assert_called_once()

    def test_codigo_invalido_preserva_recusa(self):
        conn = self.conexao(None)
        with (
            patch.object(auth, "get_db_connection", return_value=conn),
            patch.object(auth, "_consumir_codigo", return_value=None),
        ):
            r = self.client.post("/auth/confirmar-email", json=PEDIDOS["confirmar-email"])
        self.assertEqual(r.status_code, 400)
        conn.commit.assert_called_once()
        conn.close.assert_called_once()

    def test_recuperar_e_reenviar_sem_conta_preservam_resposta_neutra(self):
        for rota in ("recuperar-senha", "reenviar-codigo"):
            with self.subTest(rota=rota):
                conn = self.conexao(None)
                with patch.object(auth, "get_db_connection", return_value=conn):
                    r = self.client.post("/auth/" + rota, json=PEDIDOS[rota])
                self.assertEqual(r.status_code, 202)
                self.assertTrue(r.is_json)
                conn.close.assert_called_once()
        self.email.assert_not_called()


if __name__ == "__main__":
    unittest.main()