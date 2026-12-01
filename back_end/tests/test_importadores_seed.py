"""Testes offline dos importadores administrativos de eletropostos e diesel medio."""
from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import importar_diesel_medio_seed as imp_diesel
from scripts import importar_eletropostos_seed as imp_eletro


class BancoSeedSimulado:
    def __init__(self):
        self.salvo = {
            "usuarios": {
                30001: {
                    "id": 30001,
                    "nome": "Litro de Ouro Oficial",
                    "email": "litrodeourooficial@gmail.com",
                    "karma": 0,
                    "email_verificado": 1,
                },
                2: {
                    "id": 2,
                    "nome": "Motorista Comum",
                    "email": "motorista@exemplo.com",
                    "karma": 15,
                    "email_verificado": 1,
                },
            },
            "postos": {
                posto_id: {
                    "id": posto_id,
                    "mapbox_id": f"osm:node:{1000 + posto_id}",
                    "nome": f"Posto Convencional {posto_id}",
                    "tipo_posto": "Convencional",
                }
                for posto_id in range(1, 56)
            },
            "ofertas": {},
            "precos": [],
        }
        self.trabalho = copy.deepcopy(self.salvo)
        self.commits = 0
        self.rollbacks = 0
        self.fechamentos = 0
        self.inicios = 0
        self.consultas: list[tuple[str, tuple]] = []
        self.falhar_no_insert_preco: int | None = None

    def begin(self):
        self.inicios += 1
        self.trabalho = copy.deepcopy(self.salvo)

    def cursor(self):
        return CursorSeedSimulado(self)

    def commit(self):
        self.commits += 1
        self.salvo = copy.deepcopy(self.trabalho)

    def rollback(self):
        self.rollbacks += 1
        self.trabalho = copy.deepcopy(self.salvo)

    def close(self):
        self.fechamentos += 1


class CursorSeedSimulado:
    def __init__(self, conn: BancoSeedSimulado):
        self.conn = conn
        self._linhas: list[dict] = []
        self._indice = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def fetchone(self):
        if self._indice >= len(self._linhas):
            return None
        linha = self._linhas[self._indice]
        self._indice += 1
        return copy.deepcopy(linha)

    def fetchall(self):
        restantes = self._linhas[self._indice :]
        self._indice = len(self._linhas)
        return copy.deepcopy(restantes)

    def execute(self, sql: str, params: tuple = ()):
        q = " ".join(sql.split()).lower()
        self.conn.consultas.append((q, params))
        self._linhas = []
        self._indice = 0

        if "historico_karma" in q or q.startswith("update usuarios"):
            raise AssertionError("Carga administrativa nao pode alterar Karma ou historico_karma.")

        if q.startswith("select id, nome, email, karma, email_verificado from usuarios where id ="):
            usuario = self.conn.trabalho["usuarios"].get(int(params[0]))
            self._linhas = [usuario] if usuario else []

        elif q.startswith("select id, nome, email, karma, email_verificado from usuarios where lower(trim(email)) ="):
            alvo = str(params[0]).strip().lower()
            self._linhas = [
                u
                for u in self.conn.trabalho["usuarios"].values()
                if u["email"].strip().lower() == alvo
            ]

        elif q.startswith("insert into postos ("):
            posto_id = int(params[0])
            self.conn.trabalho["postos"][posto_id] = {
                "id": posto_id,
                "mapbox_id": params[1],
                "nome": params[2],
                "endereco": params[3],
                "bairro": params[4],
                "cidade": params[5],
                "uf": params[6],
                "latitude": params[7],
                "longitude": params[8],
                "horario": params[9],
                "tipo_posto": params[10],
                "marca": params[11],
                "marca_origem": params[12],
            }

        elif q.startswith("select id from postos where mapbox_id ="):
            mid = params[0]
            self._linhas = [
                {"id": p["id"]}
                for p in self.conn.trabalho["postos"].values()
                if p.get("mapbox_id") == mid
            ]

        elif q.startswith("select id, nome, tipo_posto from postos where id ="):
            posto = self.conn.trabalho["postos"].get(int(params[0]))
            self._linhas = [
                {
                    "id": posto["id"],
                    "nome": posto["nome"],
                    "tipo_posto": posto["tipo_posto"],
                }
            ] if posto else []

        elif q.startswith("insert into postos_combustiveis"):
            chave = (int(params[0]), str(params[1]))
            atual = self.conn.trabalho["ofertas"].get(chave)
            if atual is None:
                self.conn.trabalho["ofertas"][chave] = {
                    "posto_id": chave[0],
                    "combustivel_codigo": chave[1],
                    "disponivel_manual": 1,
                    "manual_atualizado_por": int(params[2]),
                }
            elif "disponivel_manual = 1" in q:
                atual["disponivel_manual"] = 1
                atual["manual_atualizado_por"] = int(params[2])

        elif q.startswith("select id from registos_preco where posto_id ="):
            posto_id, usuario_id, tipo_comb = int(params[0]), int(params[1]), str(params[2])
            self._linhas = [
                {"id": idx + 1}
                for idx, reg in enumerate(self.conn.trabalho["precos"])
                if reg["posto_id"] == posto_id
                and reg["usuario_id"] == usuario_id
                and reg["tipo_combustivel"] == tipo_comb
            ]

        elif q.startswith("insert into registos_preco"):
            if (
                self.conn.falhar_no_insert_preco is not None
                and len(self.conn.trabalho["precos"]) + 1 == self.conn.falhar_no_insert_preco
            ):
                raise RuntimeError("Falha simulada durante insercao de preco")
            self.conn.trabalho["precos"].append(
                {
                    "posto_id": int(params[0]),
                    "usuario_id": int(params[1]),
                    "tipo_combustivel": str(params[2]),
                    "preco": float(params[3]),
                }
            )

        else:
            raise AssertionError(f"SQL inesperado nos testes de seed: {q}")


class ImportadoresSeedTests(unittest.TestCase):
    def setUp(self):
        self.conn = BancoSeedSimulado()
        for remendo in (
            patch.object(imp_eletro, "get_db_connection", return_value=self.conn),
            patch.object(imp_diesel, "get_db_connection", return_value=self.conn),
            patch.dict(os.environ, {"ADMIN_USUARIO_IDS": "30001"}),
        ):
            remendo.start()
            self.addCleanup(remendo.stop)

    def executar(self, modulo, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            codigo = modulo.main(argv)
        return codigo, out.getvalue(), err.getvalue()

    def test_dry_run_eletropostos_e_diesel_validam_seeds_reais_sem_abrir_banco(self):
        cod_e, out_e, _ = self.executar(imp_eletro, [])
        self.assertEqual(cod_e, 0)
        rel_e = json.loads(out_e)
        self.assertEqual(rel_e["status"], "ok")
        self.assertEqual(rel_e["modo"], "dry-run")
        self.assertEqual(rel_e["total_eletropostos"], 12)
        self.assertEqual(rel_e["com_tarifa_kwh"], 10)
        self.assertEqual(rel_e["sem_tarifa_fixa"], 2)

        cod_d, out_d, _ = self.executar(imp_diesel, [])
        self.assertEqual(cod_d, 0)
        rel_d = json.loads(out_d)
        self.assertEqual(rel_d["status"], "ok")
        self.assertEqual(rel_d["modo"], "dry-run")
        self.assertEqual(rel_d["total_registros"], 55)
        self.assertEqual(rel_d["valor_referencia"], 7.08)
        self.assertEqual(self.conn.inicios, 0)

    def test_apply_eletropostos_resolve_admin_por_email_e_garante_idempotencia(self):
        cod1, out1, _ = self.executar(imp_eletro, ["--apply"])
        self.assertEqual(cod1, 0)
        rel1 = json.loads(out1)
        self.assertEqual(rel1["status"], "aplicado")
        self.assertEqual(rel1["admin_id"], 30001)
        self.assertTrue(rel1["admin_configurado_no_runtime"])
        self.assertEqual(rel1["karma_adicionado"], 0)
        self.assertEqual(rel1["eventos_alerta_enfileirados"], 0)
        self.assertEqual(rel1["postos_processados"], 12)
        self.assertEqual(rel1["ofertas_recarga_confirmadas"], 12)
        self.assertEqual(rel1["precos_kwh_inseridos"], 10)
        self.assertEqual(rel1["precos_kwh_ja_existentes"], 0)
        self.assertEqual(self.conn.salvo["usuarios"][30001]["karma"], 0)

        # Segunda execução deve ser 100% idempotente
        cod2, out2, _ = self.executar(imp_eletro, ["--apply"])
        self.assertEqual(cod2, 0)
        rel2 = json.loads(out2)
        self.assertEqual(rel2["precos_kwh_inseridos"], 0)
        self.assertEqual(rel2["precos_kwh_ja_existentes"], 10)
        self.assertEqual(len(self.conn.salvo["precos"]), 10)

    def test_apply_diesel_medio_garante_ofertas_e_idempotencia_sem_karma(self):
        cod1, out1, _ = self.executar(imp_diesel, ["--apply"])
        self.assertEqual(cod1, 0)
        rel1 = json.loads(out1)
        self.assertEqual(rel1["status"], "aplicado")
        self.assertEqual(rel1["admin_id"], 30001)
        self.assertEqual(rel1["karma_adicionado"], 0)
        self.assertEqual(rel1["ofertas_diesel_garantidas"], 55)
        self.assertEqual(rel1["precos_diesel_inseridos"], 55)
        self.assertEqual(rel1["precos_diesel_ja_existentes"], 0)
        self.assertEqual(rel1["postos_ignorados"], [])

        cod2, out2, _ = self.executar(imp_diesel, ["--apply", "--admin-id", "30001"])
        self.assertEqual(cod2, 0)
        rel2 = json.loads(out2)
        self.assertEqual(rel2["precos_diesel_inseridos"], 0)
        self.assertEqual(rel2["precos_diesel_ja_existentes"], 55)
        self.assertEqual(len(self.conn.salvo["precos"]), 55)

    def test_recusa_divergencia_entre_admin_id_e_admin_email_com_rollback(self):
        cod, _, err = self.executar(
            imp_eletro,
            ["--apply", "--admin-id", "2", "--admin-email", "litrodeourooficial@gmail.com"],
        )
        self.assertEqual(cod, 1)
        falha = json.loads(err)
        self.assertEqual(falha["status"], "interrompido")
        self.assertEqual(falha["etapa"], "validar_conta_admin")
        self.assertEqual(self.conn.commits, 0)
        self.assertEqual(self.conn.rollbacks, 1)

    def test_recusa_conta_admin_nao_verificada(self):
        self.conn.salvo["usuarios"][30001]["email_verificado"] = 0
        cod, _, err = self.executar(imp_diesel, ["--apply"])
        self.assertEqual(cod, 1)
        self.assertIn("email_verificado = 1", json.loads(err)["erro"])
        self.assertEqual(self.conn.commits, 0)

    def test_falha_no_meio_da_gravacao_reverte_toda_transacao(self):
        self.conn.falhar_no_insert_preco = 4
        cod, _, err = self.executar(imp_eletro, ["--apply"])
        self.assertEqual(cod, 1)
        self.assertEqual(json.loads(err)["status"], "interrompido")
        self.assertEqual(self.conn.commits, 0)
        self.assertEqual(self.conn.rollbacks, 1)
        self.assertEqual(self.conn.salvo["precos"], [])
        self.assertNotIn(56, self.conn.salvo["postos"])

    def test_relatorio_nao_sobrescreve_arquivo_existente(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "relatorio_existente.json"
            destino.write_text("{}", encoding="utf-8")
            cod, _, err = self.executar(imp_eletro, ["--relatorio", str(destino)])
            self.assertEqual(cod, 1)
            self.assertIn("relatorio", json.loads(err)["erro"])


if __name__ == "__main__":
    unittest.main()