"""Rota e registrador de Karma reais; JWT real e banco transacional simulado."""
import copy
from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

import jwt
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rotas import votos

SEGREDO_TESTE = "chave-sintetica-dos-testes-de-votos-sem-uso-real"


class BancoVotos:
    def __init__(self):
        self.salvo = {
            "autor": 7, "karma": 10, "confianca": 1,
            "votos": {}, "historico": [], "registro_existe": True,
        }
        self.trabalho = copy.deepcopy(self.salvo)
        self.commits = 0
        self.rollbacks = 0
        self.fechamentos = 0
        self.falhar_historico = False
        self.perder_resposta_commit = False

    def cursor(self):
        return CursorVotos(self)

    def rollback(self):
        self.rollbacks += 1
        self.trabalho = copy.deepcopy(self.salvo)

    def commit(self):
        self.commits += 1
        self.salvo = copy.deepcopy(self.trabalho)
        if self.perder_resposta_commit:
            self.perder_resposta_commit = False
            raise ConnectionError("resposta-sintetica-perdida")

    def close(self):
        self.fechamentos += 1


class CursorVotos:
    def __init__(self, banco):
        self.banco = banco
        self.resposta = None
        self.lastrowid = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def fetchone(self):
        return copy.deepcopy(self.resposta)

    def execute(self, sql, params=()):
        q = " ".join(sql.split()).lower()
        d = self.banco.trabalho
        self.resposta = None

        if q.startswith("select usuario_id from registos_preco"):
            if d["registro_existe"]:
                self.resposta = {"usuario_id": d["autor"]}
        elif q.startswith("select id from usuarios"):
            self.resposta = {"id": d["autor"]}
        elif q.startswith("select id,tipo_voto from votos_registos"):
            self.resposta = d["votos"].get(params[0])
        elif q.startswith("insert into votos_registos"):
            registo_id, usuario_id, tipo = params
            self.lastrowid = len(d["votos"]) + 1
            d["votos"][usuario_id] = {"id": self.lastrowid, "tipo_voto": tipo}
        elif q.startswith("update votos_registos"):
            tipo, ident = params
            for voto in d["votos"].values():
                if voto["id"] == ident:
                    voto["tipo_voto"] = tipo
        elif q.startswith("update registos_preco"):
            d["confianca"] += params[0]
        elif q.startswith("select count(*) as total from historico_karma"):
            prefixo = params[2].removesuffix("%")
            self.resposta = {"total": sum(
                h["usuario_id"] == params[0] and h["registo_id"] == params[1]
                and h["origem"].startswith(prefixo) for h in d["historico"]
            )}
        elif q.startswith("select id from historico_karma"):
            self.resposta = next((
                {"id": i + 1} for i, h in enumerate(d["historico"])
                if h["usuario_id"] == params[0] and h["origem"] == params[1]
            ), None)
        elif q.startswith("update usuarios set karma"):
            d["karma"] += params[0]
        elif q.startswith("select karma from usuarios"):
            self.resposta = {"karma": d["karma"]}
        elif q.startswith("insert into historico_karma"):
            if self.banco.falhar_historico:
                raise RuntimeError("falha-sintetica-no-historico")
            usuario, origem, motivo, pontos, saldo, registro = params
            d["historico"].append(dict(
                usuario_id=usuario, origem=origem, motivo=motivo,
                pontos=pontos, saldo_apos=saldo, registo_id=registro,
            ))
        elif q.startswith("select r.id as registo_id"):
            usuario_id, registo_id = params
            proprio = d["votos"].get(usuario_id)
            self.resposta = {
                "registo_id": registo_id, "usuario_id": d["autor"],
                "confianca_score": d["confianca"],
                "positivos": sum(v["tipo_voto"] == "positivo" for v in d["votos"].values()),
                "negativos": sum(v["tipo_voto"] == "negativo" for v in d["votos"].values()),
                "meu_voto": proprio["tipo_voto"] if proprio else None,
            }
        else:
            raise AssertionError("SQL inesperado no banco simulado.")


class VotosKarmaTests(unittest.TestCase):
    def setUp(self):
        self.banco = BancoVotos()
        self.app = Flask("votos_karma")
        self.app.config.update(TESTING=True, SECRET_KEY=SEGREDO_TESTE)
        self.app.logger.disabled = True
        self.app.register_blueprint(votos.votos_bp)
        self.client = self.app.test_client()
        sessao = MagicMock()
        sessao.cursor.return_value.__enter__.return_value.fetchone.return_value = {"versao_token": 0}
        for remendo in (
            patch.object(votos, "get_db_connection", return_value=self.banco),
            patch("app.utils.decorator.get_db_connection", return_value=sessao),
        ):
            remendo.start()
            self.addCleanup(remendo.stop)

    def headers(self, usuario=9):
        token = jwt.encode({
            "usuario_id": usuario, "ver": 0,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        }, SEGREDO_TESTE, algorithm="HS256")
        return {"Authorization": "Bearer " + token}

    def votar(self, tipo="positivo", usuario=9):
        return self.client.post(
            "/precos/99/votar", json={"voto": tipo}, headers=self.headers(usuario),
        )

    def test_positivo_grava_voto_confianca_karma_e_historico(self):
        r = self.votar()
        self.assertEqual(r.status_code, 200)
        d = self.banco.salvo
        self.assertEqual(d["confianca"], 2)
        self.assertEqual(d["karma"], 12)
        self.assertEqual(d["historico"][0]["pontos"], 2)
        self.assertEqual(d["historico"][0]["origem"], "voto:1:1")
        self.assertEqual(self.banco.commits, 1)

    def test_negativo_aplica_menos_dois_no_autor(self):
        self.assertEqual(self.votar("negativo").status_code, 200)
        self.assertEqual(self.banco.salvo["karma"], 8)
        self.assertEqual(self.banco.salvo["historico"][0]["pontos"], -2)

    def test_repetir_mesmo_voto_nao_duplica_karma_ou_historico(self):
        self.assertEqual(self.votar().status_code, 200)
        antes = copy.deepcopy(self.banco.salvo)
        self.assertEqual(self.votar().status_code, 200)
        self.assertEqual(self.banco.salvo, antes)

    def test_trocas_conservam_saldo_e_origens_distintas(self):
        for tipo in ("positivo", "negativo", "positivo"):
            self.assertEqual(self.votar(tipo).status_code, 200)
        historico = self.banco.salvo["historico"]
        self.assertEqual([h["pontos"] for h in historico], [2, -4, 4])
        self.assertEqual([h["origem"] for h in historico], ["voto:1:1", "voto:1:2", "voto:1:3"])
        self.assertEqual(self.banco.salvo["karma"], 12)
        self.assertEqual(len(self.banco.salvo["votos"]), 1)

    def test_falha_do_historico_reverte_voto_confianca_e_karma(self):
        self.banco.falhar_historico = True
        antes = copy.deepcopy(self.banco.salvo)
        r = self.votar()
        self.assertEqual(r.status_code, 503)
        self.assertTrue(r.is_json)
        self.assertEqual(self.banco.salvo, antes)
        self.assertEqual(self.banco.trabalho, antes)
        self.assertEqual(self.banco.commits, 0)

    def test_commit_com_resposta_perdida_nao_duplica_na_repeticao(self):
        self.banco.perder_resposta_commit = True
        self.assertEqual(self.votar().status_code, 503)
        self.assertEqual(self.banco.salvo["karma"], 12)
        self.assertEqual(self.votar().status_code, 200)
        self.assertEqual(self.banco.salvo["karma"], 12)
        self.assertEqual(len(self.banco.salvo["historico"]), 1)

    def test_voto_proprio_recusado_sem_gravacao(self):
        self.assertEqual(self.votar(usuario=7).status_code, 400)
        self.assertEqual(self.banco.salvo["historico"], [])
        self.assertEqual(self.banco.commits, 0)

    def test_consulta_nao_atualiza_karma(self):
        antes = copy.deepcopy(self.banco.salvo)
        r = self.client.get("/precos/99/votos", headers=self.headers())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.banco.salvo, antes)
        self.assertEqual(self.banco.commits, 0)

    def test_sem_token_recusa_antes_de_gravar(self):
        r = self.client.post("/precos/99/votar", json={"voto": "positivo"})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(self.banco.commits, 0)

    def test_tipo_invalido_nao_grava(self):
        self.assertEqual(self.votar("outro").status_code, 400)
        self.assertEqual(self.banco.commits, 0)

    def test_registro_ausente_nao_grava(self):
        self.banco.salvo["registro_existe"] = False
        self.banco.rollback()
        self.assertEqual(self.votar().status_code, 404)
        self.assertEqual(self.banco.commits, 0)


if __name__ == "__main__":
    unittest.main()