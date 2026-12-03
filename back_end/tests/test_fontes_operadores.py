import copy
from datetime import datetime,timedelta,timezone
import unittest
from services.fontes_operadores import ler_vapt,projetar
from services.deduplicacao_eletropostos import preparar_registro,rua_numero
from scripts.complementar_operador_vapt import selecionar


class OperadoresTests(unittest.TestCase):
    def setUp(self):
        self.agora=datetime.now(timezone.utc)
        self.p={'status':'ok','html_sha256':'a'*64,'consultado_em_utc':self.agora.isoformat(),
            'dados':{'id':1,'name':'VAPT - Intense Body Center','address':'Av. Piauí, 595 - Estados, João Pessoa - PB, Brasil',
            'latitude':-7.114,'longitude':-34.85346,'hours':None,'priceKwh':1.7,'rede_publicada':'VAPT',
            'enabled':True,'acesso_publicado':'Público','maxReportedPower':60,'stations':[{'outlets':[{'connectorName':'CCS2'}]}]}}
        self.s={'id':'pb-joao-pessoa-intense-body-center','place':'Academia Intense Body Center','city':'João Pessoa','uf':'PB',
            'lat':-7.114002,'lng':-34.853461,'address':'Avenida Piauí, 623 – Estados, João Pessoa - PB','hours':'Aberto 24h','open_24h':True}
        self.f={'url':'https://vaptrecarga.com.br/wp-content/themes/vapt/assets/data/stations.json?v=123',
            'http':200,'html_sha256':'b'*64,'consultado_em_utc':self.agora.isoformat(),
            'gerado_em':(self.agora-timedelta(days=14)).date().isoformat(),'estacao':self.s}
    def test_prioridade_do_operador_tem_prova_sem_apagar_o_original(self):
        antes=copy.deepcopy(self.p);c=projetar(self.p,self.f,self.agora)
        self.assertEqual(self.p,antes);self.assertEqual(c['dados_originais'],antes['dados'])
        self.assertIn('623',c['dados']['address']);self.assertEqual(c['dados']['hours'],'24h')
        self.assertIn('595',c['proveniencia_operador']['valores_principais_preservados']['address'])
        self.assertEqual(c['consultado_em_utc'],antes['consultado_em_utc'])
        r=preparar_registro(c);self.assertIsNone(r['referencia_kwh']);self.assertEqual(r['bairro'],'Estados')
    def test_nao_cria_tarifa_se_o_operador_nao_publica(self):
        self.p['dados']['priceKwh']=None
        with self.assertRaisesRegex(ValueError,'Tarifa'):preparar_registro(projetar(self.p,self.f,self.agora))
    def test_acesso_restrito_nao_e_apagado_pelo_mapa_publico(self):
        self.p['dados']['acesso_publicado']='Restrito'
        with self.assertRaisesRegex(ValueError,'Acesso'):preparar_registro(projetar(self.p,self.f,self.agora))
    def test_rede_divergente_ou_nome_generico_nao_identifica_local(self):
        self.p['dados']['rede_publicada']='Outra rede'
        with self.assertRaisesRegex(ValueError,'Identidade'):projetar(self.p,self.f,self.agora)
        self.p['dados'].update(rede_publicada='VAPT',name='VAPT')
        with self.assertRaisesRegex(ValueError,'Identidade'):projetar(self.p,self.f,self.agora)
    def test_mesmo_nome_distante_nao_autoriza_mover_cadastro(self):
        self.s['lat']=-7.12
        with self.assertRaisesRegex(ValueError,'Identidade'):projetar(self.p,self.f,self.agora)
    def test_data_captura_e_data_geracao_sao_verificadas_separadamente(self):
        self.f['gerado_em']=(self.agora-timedelta(days=31)).date().isoformat()
        with self.assertRaisesRegex(ValueError,'geração'):ler_vapt(self.f,self.agora)
        self.f['gerado_em']=self.agora.date().isoformat();self.f['consultado_em_utc']=(self.agora-timedelta(days=3)).isoformat()
        with self.assertRaisesRegex(ValueError,'Captura'):ler_vapt(self.f,self.agora)
    def test_url_arbitraria_e_hash_invalido_sao_recusados(self):
        for campo,valor in [('url','https://exemplo.invalid/stations.json'),('html_sha256','x')]:
            f=copy.deepcopy(self.f);f[campo]=valor
            with self.subTest(campo=campo),self.assertRaises(ValueError):ler_vapt(f,self.agora)
    def test_horario_publicado_nao_e_deduzido_do_nome(self):
        self.s.update(place='Academia Intense Body Center 24h',hours=None)
        with self.assertRaisesRegex(ValueError,'Horário'):ler_vapt(self.f,self.agora)
        self.s.update(hours='Todos os dias, 06:00–22:00',open_24h=False)
        self.assertEqual(ler_vapt(self.f,self.agora)['horario'],'Diário 06:00-22:00')
    def test_flag_e_horario_conflitantes_nao_sao_corrigidos_por_supor(self):
        self.s['open_24h']=False
        with self.assertRaisesRegex(ValueError,'Horário'):ler_vapt(self.f,self.agora)
    def test_duas_identidades_e_ids_duplicados_nao_sao_escolhidos(self):
        outra={**self.s,'id':'pb-joao-pessoa-intense-segunda-ficha'}
        doc={'stations':[self.s,outra],'generated_at':self.f['gerado_em'],'total_sites':2}
        r,_=selecionar([self.p],doc,self.f)
        self.assertFalse(r['fontes_por_id']);self.assertEqual(r['decisoes'][0]['estado'],'identidade_nao_unica')
        doc['stations'][1]=self.s
        with self.assertRaisesRegex(ValueError,'Identificadores'):selecionar([self.p],doc,self.f)
    def test_abreviacao_de_logradouro_nao_confunde_numeros(self):
        self.assertEqual(rua_numero('R. Dep. Odon Bezerra, 64'),rua_numero('Rua Deputado Odon Bezerra, 64'))
        self.assertNotEqual(rua_numero('R. Dep. Odon Bezerra, 64'),rua_numero('Rua Deputado Odon Bezerra, 66'))


if __name__=='__main__':unittest.main()
