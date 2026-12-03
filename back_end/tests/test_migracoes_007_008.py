"""Contrato das duas novas migrações e rejeição de estruturas parciais."""
import copy
from pathlib import Path
import unittest
from unittest.mock import Mock
from services.contrato_migracoes import load_migrations, MigrationError
from services.plano_migracoes import make_plan
from services.validacao_migracoes import validate_structure
from test_infra_banco import FakeDB

ROOT=Path(__file__).resolve().parents[1]


class MigracoesNovasTests(unittest.TestCase):
    def test_carregadas_em_ordem_somente_create(self):
        novas=load_migrations(ROOT/'migrations')[6:]
        self.assertEqual([m['versao'][:3] for m in novas],['007','008'])
        self.assertTrue(all(len(m['statements'])==1 and m['statements'][0].startswith('CREATE TABLE') for m in novas))
    def test_estruturas_parciais_nunca_adotadas(self):
        for versao,tabela in ((6,'pedidos_preco'),(7,'retencao_arquivos')):
            db=FakeDB(); db.tables[tabela]='InnoDB'
            with self.assertRaisesRegex(MigrationError,'Estrutura sem registro'):
                make_plan(db.cursor(),[load_migrations(ROOT/'migrations')[versao]])
    def schema_recibos(self):
        db=FakeDB(); tabela='pedidos_preco'; db.tables[tabela]='InnoDB'
        for nome,tipo in (('usuario_id','int'),('chave','char(32)'),('assinatura','char(64)'),('resposta','json'),('criado_em','datetime')):
            db.column(tabela,nome,tipo,False,'ascii_bin' if nome in ('chave','assinatura') else None)
        db.index(tabela,'PRIMARY',('usuario_id','chave'),True)
        return {'tables':db.tables,'columns':db.columns,'indexes':db.indexes}
    def test_recibo_exige_fk_cascade_pk_e_collation(self):
        cursor=Mock(); cursor.fetchall.return_value=[{'tabela':'usuarios','coluna':'id','exclusao':'CASCADE'}]
        schema=self.schema_recibos(); validate_structure(cursor,schema,'007')
        cursor.fetchall.return_value=[]
        with self.assertRaises(MigrationError): validate_structure(cursor,schema,'007')
        cursor.fetchall.return_value=[{'tabela':'usuarios','coluna':'id','exclusao':'CASCADE'}]
        for campo,valor in (('collation','ascii_general_ci'),('nulo','YES'),('tipo','varchar(32)')):
            ruim=copy.deepcopy(schema); ruim['columns'][('pedidos_preco','chave')][campo]=valor
            with self.assertRaises(MigrationError): validate_structure(cursor,ruim,'007')
    def test_fila_exige_check_exato_e_indice(self):
        db=FakeDB(); tabela='retencao_arquivos'; db.tables[tabela]='InnoDB'
        for nome,tipo,nulo in (('id','char(64)',False),('categoria','varchar(16)',False),('caminho','varchar(500)',False),
                ('versao','varchar(128)',False),('contexto','json',False),('estado','varchar(16)',False),
                ('criado_em','datetime',False),('removido_em','datetime',True)):
            db.column(tabela,nome,tipo,nulo,'ascii_bin' if nome in ('id','categoria','estado') else None)
        db.index(tabela,'PRIMARY',('id',),True); db.index(tabela,'idx_retencao_estado',('estado','id'))
        schema={'tables':db.tables,'columns':db.columns,'indexes':db.indexes}
        cursor=Mock(); cursor.fetchone.return_value={'Create Table':"CREATE TABLE t (CONSTRAINT ck_retencao_estado CHECK (estado IN ('planejado','removido')))"}
        validate_structure(cursor,schema,'008')
        cursor.fetchone.return_value={'Create Table':"CREATE TABLE t (CONSTRAINT ck_retencao_estado CHECK (estado IS NOT NULL))"}
        with self.assertRaises(MigrationError): validate_structure(cursor,schema,'008')
        schema['indexes']=[]
        with self.assertRaises(MigrationError): validate_structure(cursor,schema,'008')


if __name__=='__main__': unittest.main()
