"""Repetição, rollback e confirmação perdida com rotas e transação simulada."""
import copy
import os
import unittest
from unittest.mock import patch
from test_precos_lote import Conexao, Cursor
import test_precos_lote as base
from app.rotas import precos


class CursorRecibos(Cursor):
    def execute(self, sql, params=()):
        q = " ".join(sql.lower().split())
        if "from pedidos_preco" in q:
            self.resposta = self.conn.trabalho["recibos"].get(tuple(params))
        elif q.startswith("insert into pedidos_preco"):
            if self.conn.falhar_recibo:
                raise RuntimeError("falha-sintetica-no-recibo")
            usuario, chave, assinatura, resposta = params
            self.conn.trabalho["recibos"][(usuario, chave)] = {"assinatura": assinatura, "resposta": resposta}
        else:
            super().execute(sql, params)


class BancoRecibos(Conexao):
    def __init__(self):
        super().__init__()
        self.salvo["recibos"] = {}
        self.trabalho = copy.deepcopy(self.salvo)
        self.falhar_recibo = False

    def cursor(self):
        return CursorRecibos(self)


class IdempotenciaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.PrecosLoteTests.setUpClass()

    def setUp(self):
        self.banco = BancoRecibos()
        self.client = base.PrecosLoteTests.app.test_client()
        self.dados = base.PrecosLoteTests().dados()
        self.chave = "a" * 32
        self.headers = {"Authorization": "Bearer " + base.PrecosLoteTests.token, "Idempotency-Key": self.chave}
        for p in (patch.object(precos, "get_db_connection", return_value=self.banco),
                  patch.dict(os.environ, {"IDEMPOTENCIA_PRECOS_ATIVA": "true"}),
                  patch("app.utils.decorator.get_db_connection", return_value=Conexao()),
                  patch.object(precos, "COOLDOWN_MINUTOS", 15)):
            p.start(); self.addCleanup(p.stop)

    def enviar(self, dados=None):
        return self.client.post("/precos/lote", json=self.dados if dados is None else dados, headers=self.headers)

    def test_repeticao_devolve_ids_originais_sem_karma_eventos_ou_precos_novos(self):
        primeira = self.enviar()
        self.assertEqual(primeira.status_code, 201)
        antes = copy.deepcopy(self.banco.salvo)
        segunda = self.enviar()
        self.assertEqual(segunda.status_code, 201)
        self.assertEqual(segunda.get_json(), primeira.get_json())
        self.assertEqual(segunda.headers["Idempotency-Replayed"], "true")
        self.assertEqual(self.banco.salvo, antes)

    def test_commit_confirmado_mas_resposta_perdida_e_recuperado(self):
        self.banco.commit_incerto = True
        self.assertEqual(self.enviar().status_code, 500)
        self.banco.commit_incerto = False
        self.assertEqual(self.enviar().status_code, 201)
        self.assertEqual(len(self.banco.salvo["precos"]), 2)
        self.assertEqual(len(self.banco.salvo["eventos"]), 2)
        self.assertEqual(self.banco.salvo["karma"], 10)

    def test_conteudo_diferente_com_mesma_chave_e_recusado(self):
        self.assertEqual(self.enviar().status_code, 201)
        dados = copy.deepcopy(self.dados)
        dados["itens"][0]["preco"] = "7.00"
        self.assertEqual(self.enviar(dados).status_code, 409)
        self.assertEqual(len(self.banco.salvo["precos"]), 2)

    def test_falha_no_recibo_reverte_toda_operacao(self):
        self.banco.falhar_recibo = True
        self.assertEqual(self.enviar().status_code, 500)
        self.assertEqual(self.banco.salvo["precos"], [])
        self.assertEqual(self.banco.salvo["karma"], 0)
        self.assertEqual(self.banco.salvo["recibos"], {})

    def test_consulta_recupera_recebido_sem_novo_gps(self):
        original = self.enviar().get_json()
        r = self.client.get("/precos/pedidos/" + self.chave, headers=self.headers)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), original)

    def test_chave_ausente_e_invalida_nao_expoem_outros_recibos(self):
        import jwt
        self.enviar()
        app=base.PrecosLoteTests.app
        claims=jwt.decode(base.PrecosLoteTests.token,app.config['SECRET_KEY'],algorithms=['HS256'])
        claims['usuario_id']=8
        outro=jwt.encode(claims,app.config['SECRET_KEY'],algorithm='HS256')
        self.assertEqual(self.client.get('/precos/pedidos/'+self.chave,
            headers={'Authorization':'Bearer '+outro}).status_code,404)
        self.assertEqual(self.client.get("/precos/pedidos/" + "b" * 32, headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get("/precos/pedidos/invalida", headers=self.headers).status_code, 400)

    def test_replay_precede_disponibilidade_alterada_e_cooldown(self):
        original = self.enviar().get_json()
        self.banco.ofertas["gasolina_comum"] = 0
        dados = copy.deepcopy(self.dados)
        dados.pop("latitude")
        dados.pop("longitude")
        self.assertEqual(self.enviar(dados).get_json(), original)

    def test_recurso_desativado_recusa_chave_sem_gravar(self):
        with patch.dict(os.environ, {"IDEMPOTENCIA_PRECOS_ATIVA": "false"}):
            self.assertEqual(self.enviar().status_code, 503)
        self.assertEqual(self.banco.salvo["precos"], [])


if __name__ == "__main__": unittest.main()
