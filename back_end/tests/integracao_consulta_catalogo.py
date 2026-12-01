"""Executa a suíte de consulta no TiDB usando fixtures CTE somente SELECT.

Não cria tabelas, migrações ou registros: os nomes das tabelas da aplicação
são sombreados por CTEs de valores sintéticos em cada instrução.
"""
import argparse
import hashlib
import io
import json
import re
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_consulta_catalogo_sql import BancoConsulta, ConsultaSQLTests
from scripts import importar_catalogo_eletropostos as importador

TABELAS = ("postos", "postos_combustiveis", "registos_preco", "usuarios", "referencias_medias_iniciais", "eventos_preco")


class CursorFixture:
    def __init__(self, fixture, remoto):
        self.fixture = fixture
        self.cursor = remoto.cursor()

    def __enter__(self):
        self.cursor.__enter__()
        return self

    def __exit__(self, *args):
        return self.cursor.__exit__(*args)

    def execute(self, sql, params=()):
        consulta = sql.strip()
        if consulta.split()[0].upper() not in ("SELECT", "WITH") or ";" in consulta:
            raise ValueError("Somente uma consulta SELECT é permitida.")
        ctes, valores = [], []
        for tabela in TABELAS:
            cur = self.fixture.conn.execute("SELECT * FROM " + tabela)
            colunas = [c[0] for c in cur.description]
            linhas = cur.fetchall()
            selecoes = []
            for linha in linhas:
                selecoes.append("SELECT " + ",".join(
                    "CAST(%s AS DATETIME)" if c in ("data_registro", "criado_em") else "%s"
                    if c not in ("periodo_inicio", "periodo_fim") else "CAST(%s AS DATE)"
                    for c in colunas))
                valores.extend(tuple(linha))
            if not selecoes:
                selecoes = ["SELECT " + ",".join(["NULL"] * len(colunas)) + " WHERE 1=0"]
            ctes.append(tabela + "(" + ",".join(colunas) + ") AS (" + " UNION ALL ".join(selecoes) + ")")
        inicio = "WITH " + ",".join(ctes)
        consulta = inicio + ("," + consulta[4:] if consulta.upper().startswith("WITH ") else " " + consulta)
        self.cursor.execute(consulta, (*valores, *params))

    def fetchall(self):
        return self.cursor.fetchall()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relatorio", type=Path, required=True)
    args = parser.parse_args(argv)
    conn = None
    try:
        if args.relatorio.exists() or args.relatorio.suffix.lower() != ".json":
            raise ValueError("Use relatório JSON novo.")
        conn, _ = importador.abrir("litro_de_ouro", 30001, True)
        with conn.cursor() as cursor:
            cursor.execute("SELECT DATABASE() AS banco, VERSION() AS versao")
            destino = cursor.fetchone()
        if not destino or destino["banco"] != "litro_de_ouro" or "tidb" not in destino["versao"].lower():
            raise ValueError("Destino TiDB não confirmado.")
        with patch.object(BancoConsulta, "cursor", lambda fixture: CursorFixture(fixture, conn)):
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(ConsultaSQLTests)
            resultado = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        hashes = {nome: hashlib.sha256((ROOT / nome).read_bytes()).hexdigest() for nome in (
            "services/consultas_precos.py", "services/selecao_catalogo.py", "services/catalogo_postos.py",
            "app/rotas/postos.py", "app/rotas/atividade.py", "tests/test_consulta_catalogo_sql.py",
            "tests/integracao_consulta_catalogo.py",
        )}
        relatorio = dict(
            status="ok" if resultado.wasSuccessful() else "falha",
            versao_servidor=destino["versao"],
            modo="select_com_fixtures_cte_sem_escrita_no_tidb", testes=resultado.testsRun,
            falhas=[caso.id() for caso, _ in resultado.failures],
            erros=[caso.id() for caso, _ in resultado.errors], fontes_sha256=hashes,
            codigos_sql=sorted(set(re.findall(
                r"pymysql\.err\.\w+: \((\d+),", "\n".join(t for _, t in resultado.errors)
            ))),
            tipos_erros={caso.id(): t.strip().splitlines()[-1].split(":", 1)[0]
                          for caso, t in resultado.errors},
        )
        importador.salvar(args.relatorio, relatorio)
        print(json.dumps(relatorio))
        return 0 if resultado.wasSuccessful() else 2
    except Exception as erro:
        from pymysql.err import MySQLError
        print(json.dumps(dict(status="interrompido", erro_tipo=type(erro).__name__, codigo_mysql=(
            erro.args[0] if isinstance(erro, MySQLError) and erro.args and type(erro.args[0]) is int else None))))
        return 2
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
