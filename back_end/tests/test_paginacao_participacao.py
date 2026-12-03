"""Consultas e rotas reais sobre 220 itens por conta em SQLite isolado."""
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
import jwt
from flask import Flask
import test_exclusao_conta as base
from app.rotas import participacao


class CursorDatas(base.Cursor):
    def fetchall(self):
        rows = super().fetchall()
        for row in rows:
            for campo in ("criado_em", "lida_em"):
                if isinstance(row.get(campo), str): row[campo] = datetime.fromisoformat(row[campo])
        return rows


class Banco(base.Banco):
    def cursor(self): return CursorDatas(self)


class PaginacaoTests(unittest.TestCase):
    def setUp(self):
        self.banco = Banco()
        self.addCleanup(self.banco.sql.close)
        self.banco.sql.executescript("""
            CREATE TABLE postos(id INTEGER PRIMARY KEY,nome TEXT);
            INSERT INTO postos VALUES(1,'Posto simulado');
            CREATE TABLE notificacoes(id INTEGER PRIMARY KEY, usuario_id INTEGER, posto_id INTEGER,
                combustivel_codigo TEXT,preco_anterior REAL,preco_novo REAL,criado_em TEXT,lida_em TEXT);
        """)
        for i in range(1,221):
            self.banco.sql.execute("INSERT INTO notificacoes VALUES(?,9,1,'etanol',4,3,'2026-12-02 12:00:00',NULL)", (i,))
            self.banco.sql.execute("INSERT INTO historico_karma VALUES(?,9,?,'Evento',1,?,NULL,'2026-12-02 12:00:00')", (i, f'teste:{i}', i))
        self.banco.sql.execute("INSERT INTO notificacoes VALUES(999,7,1,'etanol',4,3,'2026-12-02 12:00:00',NULL)")
        self.banco.commit()
        app=Flask('paginacao'); app.config.update(TESTING=True,SECRET_KEY=base.SEGREDO)
        app.register_blueprint(participacao.participacao_bp)
        self.client=app.test_client()
        token=jwt.encode({'usuario_id':9,'ver':0,'exp':datetime.now(timezone.utc)+timedelta(minutes=5)},base.SEGREDO,algorithm='HS256')
        self.headers={'Authorization':'Bearer '+token}
        for p in (patch.object(participacao,'get_db_connection',return_value=self.banco),
                  patch('app.utils.decorator.get_db_connection',return_value=self.banco)):
            p.start(); self.addCleanup(p.stop)

    def get(self,url): return self.client.get(url,headers=self.headers)

    def test_percorre_todos_os_avisos_sem_duplicar_ou_omitir(self):
        cursor=None; ids=[]
        while True:
            body=self.get('/notificacoes'+('?antes='+cursor if cursor else '')).get_json()
            self.assertEqual(body['nao_lidas'],220)
            ids.extend(i['id'] for i in body['itens'])
            cursor=body['proximo_cursor']
            if not cursor: break
        self.assertEqual(ids,list(range(220,0,-1)))

    def test_karma_paginado_preserva_saldo_global(self):
        primeira=self.get('/atividade/karma?limite=100').get_json()
        self.assertEqual(len(primeira['itens']),100)
        segunda=self.get('/atividade/karma?limite=100&antes='+primeira['proximo_cursor']).get_json()
        self.assertEqual(segunda['itens'][0]['id'],120)
        self.assertEqual(segunda['saldo'],10)

    def test_insercao_entre_paginas_nao_desloca_cursor(self):
        primeira=self.get('/notificacoes').get_json()
        self.banco.sql.execute("INSERT INTO notificacoes VALUES(221,9,1,'etanol',4,3,'2026-12-02 12:00:00',NULL)")
        self.banco.commit()
        segunda=self.get('/notificacoes?antes='+primeira['proximo_cursor']).get_json()
        self.assertEqual(segunda['itens'][0]['id'],170)
        self.assertEqual(segunda['nao_lidas'],221)
        self.assertEqual(self.get('/notificacoes').get_json()['itens'][0]['id'],221)

    def test_parametros_invalidos_sao_recusados(self):
        for q in ('antes=0','antes=-1','antes=abc','limite=101','limite=0','limite=2&limite=3','antes=99999999999999999999'):
            for rota in ('/notificacoes','/atividade/karma'):
                self.assertEqual(self.get(rota+'?'+q).status_code,400,q)

    def test_ultima_pagina_e_cursor_vazio(self):
        b=self.get('/notificacoes?antes=3').get_json()
        self.assertEqual([r['id'] for r in b['itens']],[2,1])
        self.assertIsNone(b['proximo_cursor'])


if __name__=='__main__': unittest.main()
