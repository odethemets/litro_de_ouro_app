import copy
from unittest.mock import MagicMock,patch
from contextlib import redirect_stdout
import hashlib,io,json,tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from tests import test_fontes_operadores as fontes
from scripts.reconciliar_pino_eletroposto import planejar,gravar
from scripts import reconciliar_pino_eletroposto as cli


class PinoTests(unittest.TestCase):
    def setUp(self):
        fixture=fontes.OperadoresTests();fixture.setUp()
        self.c={**fixture.p,'url':'https://carregados.com.br/estacoes/exemplo-1','fonte_operador':fixture.f}
        self.atual={'id':42,'mapbox_id':'manual:eletroposto:exemplo','nome':'Cadastro existente',
            'endereco':'Avenida Piauí, 623','cidade':'João Pessoa','uf':'PB','tipo_posto':'Eletroposto',
            'latitude':-7.115,'longitude':-34.85346}
    def test_corrige_so_coordenadas_publicadas_sem_mutar_entradas(self):
        antes=copy.deepcopy(self.atual);p=planejar(self.atual,self.c)
        self.assertEqual(set(p['alteracoes']),{'latitude','longitude'})
        self.assertEqual(p['alteracoes']['latitude'],self.c['fonte_operador']['estacao']['lat'])
        self.assertEqual(self.atual,antes)
    def test_repeticao_nao_propoe_novo_ajuste(self):
        p=planejar(self.atual,self.c)
        self.assertFalse(planejar({**self.atual,**p['alteracoes']},self.c)['alteracoes'])
    def test_cadastro_osm_ou_outro_tipo_nao_e_movido(self):
        for campo,valor in [('mapbox_id','osm:node:1'),('tipo_posto','Convencional')]:
            with self.subTest(campo=campo),self.assertRaises(ValueError):planejar({**self.atual,campo:valor},self.c)
    def test_endereco_municipio_e_limite_de_deslocamento_sao_barreiras(self):
        for campo,valor in [('endereco','Avenida Piauí, 624'),('cidade','Cabedelo'),('latitude',-7.2)]:
            with self.subTest(campo=campo),self.assertRaises(ValueError):planejar({**self.atual,campo:valor},self.c)
    def test_gravacao_confere_destino_e_nao_toca_precos(self):
        p=planejar(self.atual,self.c);c=MagicMock();c.rowcount=1;c.fetchone.return_value=p['alteracoes']
        self.assertEqual(gravar(c,p),1)
        sqls=[call.args[0] for call in c.execute.call_args_list]
        self.assertEqual(len(sqls),2);self.assertIn('WHERE id=%s AND mapbox_id=%s',sqls[0])
        self.assertNotIn('nome=',sqls[0]);self.assertNotIn('registos_preco',' '.join(sqls))
    def test_estado_divergente_impede_confirmacao(self):
        p=planejar(self.atual,self.c);c=MagicMock();c.rowcount=0
        with self.assertRaisesRegex(ValueError,'mudou'):gravar(c,p)
        c.rowcount=1;c.fetchone.return_value=self.atual
        with self.assertRaisesRegex(ValueError,'Conferência'):gravar(c,p)
    def test_sem_alteracao_nao_executa_sql(self):
        c=MagicMock();self.assertEqual(gravar(c,{'alteracoes':{}}),0);c.execute.assert_not_called()

    def contexto_cli(self,duplicado=False):
        conn=MagicMock();cursor=conn.cursor.return_value.__enter__.return_value
        atual=self.atual;coords=self.c['fonte_operador']['estacao'];estado={}
        def execute(sql,params=()):
            if sql.startswith('UPDATE'):estado['mudou']=True;cursor.rowcount=1
            elif 'WHERE mapbox_id=%s AND id<>' in sql:estado['resposta']={'id':99} if duplicado else None
            elif sql.startswith('SELECT id FROM usuarios'):estado['resposta']={'id':30001}
            elif sql.startswith('SELECT latitude,longitude'):estado['resposta']={'latitude':coords['lat'],'longitude':coords['lng']} if estado.get('mudou') else atual
            else:estado['resposta']=atual
        cursor.execute.side_effect=execute;cursor.fetchone.side_effect=lambda:estado['resposta']
        return conn,cursor

    def test_cli_fonte_ja_cadastrada_em_outro_id_nao_move_ou_grava_plano(self):
        conn,c=self.contexto_cli(True)
        with tempfile.TemporaryDirectory() as temp:
            saida=Path(temp)/'previa.json'
            with (patch.object(cli,'dotenv_values',return_value={'ADMIN_USUARIO_IDS':'30001'}),
                patch.object(cli,'config_from_mapping',return_value=SimpleNamespace(database='litro_de_ouro')),
                patch.object(cli,'capturas',return_value=([self.c],'a'*64)),
                patch.object(cli,'get_db_connection',return_value=conn),redirect_stdout(io.StringIO())):
                codigo=cli.main(['--capturas',temp,'--fonte-id','1','--posto-id','42','--env-file',str(Path(temp)/'env'),'--banco','litro_de_ouro','--admin-id','30001','--plano',str(saida)])
            self.assertEqual(codigo,2);self.assertFalse(saida.exists());conn.commit.assert_not_called()
            self.assertFalse(any(call.args[0].startswith('UPDATE') for call in c.execute.call_args_list))

    def test_cli_commit_incerto_guarda_backup_e_nao_tenta_de_novo(self):
        conn,_=self.contexto_cli();cfg=SimpleNamespace(database='litro_de_ouro',host='db.invalid',port=3306,user='teste')
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);plano=p/'previa.json';backup=p/'backup.json';rel=p/'relatorio.json'
            args=['--capturas',temp,'--fonte-id','1','--posto-id','42','--env-file',str(p/'env'),'--banco','litro_de_ouro','--admin-id','30001','--plano',str(plano)]
            with patch.object(cli,'dotenv_values',return_value={'ADMIN_USUARIO_IDS':'30001'}),patch.object(cli,'config_from_mapping',return_value=cfg),patch.object(cli,'capturas',return_value=([self.c],'a'*64)),patch.object(cli,'get_db_connection',return_value=conn),redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(args),0)
                sha=hashlib.sha256(plano.read_bytes()).hexdigest();conn.commit.side_effect=RuntimeError('falha privada simulada')
                log=io.StringIO()
                with redirect_stdout(log):codigo=cli.main(args+['--aplicar','--sha256',sha,'--backup',str(backup),'--relatorio',str(rel)])
            self.assertEqual(codigo,2);self.assertEqual(json.loads(log.getvalue())['status'],'resultado_incerto')
            self.assertTrue(backup.exists());self.assertFalse(rel.exists());conn.commit.assert_called_once()
            self.assertNotIn('falha privada',log.getvalue())


if __name__=='__main__':unittest.main()
