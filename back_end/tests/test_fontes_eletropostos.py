"""Fontes complementares sintéticas: identidade, proveniência e lacunas explícitas."""
import copy
from datetime import datetime,timedelta,timezone
import unittest
from services.fontes_eletropostos import combinar,ler_vatts,horario_publicado
from services.deduplicacao_eletropostos import preparar_registro


class ComplementosTests(unittest.TestCase):
    def setUp(self):
        self.agora=datetime.now(timezone.utc)
        self.principal={'status':'ok','html_sha256':'a'*64,'dados':{'id':1,'name':'Sinapse - The Poke','latitude':-7.12,'longitude':-34.85,
            'address':'Rua Exemplo, 14 - Centro, João Pessoa - PB, Brasil','hours':None,'enabled':True,
            'priceKwh':None,'stations':[{'outlets':[{'connectorName':'CCS2'}]}]}}
        self.fonte={'status':'ok','http':200,'url':'https://vatts.com.br/eletropostos/pb/joao-pessoa/exemplo/',
            'html_sha256':'b'*64,'consultado_em_utc':self.agora.isoformat(),'textos':['Horário informado: 24 horas.'],
            'ld':[{'@type':'LocalBusiness','name':'Sinapse - The Poke','geo':{'latitude':-7.12,'longitude':-34.85},
            'address':{'addressLocality':'João Pessoa','addressRegion':'PB','addressCountry':'BR','streetAddress':'Rua Exemplo, 14 - Centro, João Pessoa - PB, 58000-000'},
            'publicAccess':True,'additionalProperty':[{'name':'Preço do kWh','value':1.7,'unitText':'BRL/kWh'}],
            'amenityFeature':[{'name':'Conector CCS2 (Combo 2) — 30 kW','value':True}]}]}
    def test_completa_lacunas_com_origem_por_campo_sem_mutar_principal(self):
        anterior=copy.deepcopy(self.principal)
        c=combinar(self.principal,self.fonte,self.agora)
        self.assertEqual(c['campos'],{'horario':'24h','tarifa':1.7,'potencia_kw':30})
        self.assertEqual(c['fonte']['html_sha256'],'b'*64)
        self.assertEqual(c['fonte_principal_sha256'],'a'*64)
        self.assertEqual(self.principal,anterior)
        registro=preparar_registro({**self.principal,'fonte_complementar':self.fonte})
        self.assertEqual(registro['horario_funcionamento'],'24h');self.assertIsNone(registro['referencia_kwh'])
    def test_tarifa_divergente_nao_e_escolhida_por_suposta_recencia(self):
        self.principal['dados']['priceKwh']=2
        with self.assertRaisesRegex(ValueError,'Tarifas'):combinar(self.principal,self.fonte,self.agora)
    def test_nome_igual_com_endereco_divergente_e_recusado(self):
        self.fonte['ld'][0]['address']['streetAddress']='Rua Outra, 25'
        with self.assertRaisesRegex(ValueError,'Endereços'):combinar(self.principal,self.fonte,self.agora)
    def test_endereco_sem_tipo_e_com_cep_nao_cria_falsa_divergencia(self):
        self.fonte['ld'][0]['address']['streetAddress']='Exemplo 14, João Pessoa PB 58043-018'
        self.assertEqual(combinar(self.principal,self.fonte,self.agora)['campos']['tarifa'],1.7)
        self.fonte['ld'][0]['address']['streetAddress']='Exemplo 15, João Pessoa/PB 58043-018'
        with self.assertRaisesRegex(ValueError,'Endereços'):combinar(self.principal,self.fonte,self.agora)
    def test_coordenadas_distantes_nao_confirmam_identidade(self):
        self.fonte['ld'][0]['geo']['latitude']=-7.13
        with self.assertRaisesRegex(ValueError,'Identidade'):combinar(self.principal,self.fonte,self.agora)
    def test_nome_de_rede_sem_local_nao_confirma_identidade(self):
        self.principal['dados']['name']='VAPT';self.fonte['ld'][0]['name']='VAPT'
        with self.assertRaisesRegex(ValueError,'Identidade'):combinar(self.principal,self.fonte,self.agora)
    def test_fonte_antiga_ou_sem_hash_ou_fora_do_dominio_nao_e_aceita(self):
        casos=[('consultado_em_utc',(self.agora-timedelta(days=3)).isoformat()),('html_sha256','x'),
            ('url','https://exemplo.invalid/eletropostos/pb/joao-pessoa/exemplo/')]
        for campo,valor in casos:
            f=copy.deepcopy(self.fonte);f[campo]=valor
            with self.subTest(campo=campo),self.assertRaises(ValueError):ler_vatts(f,self.agora)
    def test_acesso_restrito_nao_gera_cadastro_publico(self):
        self.fonte['ld'][0]['publicAccess']=False
        with self.assertRaisesRegex(ValueError,'Acesso'):ler_vatts(self.fonte,self.agora)
    def test_complemento_publico_nao_apaga_restricao_principal(self):
        self.principal['dados']['acesso_publicado']='Restrito'
        with self.assertRaisesRegex(ValueError,'Acesso'):preparar_registro({**self.principal,'fonte_complementar':self.fonte})
    def test_sem_horario_publicado_nao_inventa_vinte_quatro_horas(self):
        self.fonte['textos']=[]
        c=combinar(self.principal,self.fonte,self.agora)
        self.assertNotIn('horario',c['campos'])
        with self.assertRaisesRegex(ValueError,'Horário'):preparar_registro({**self.principal,'fonte_complementar':self.fonte})
    def test_horario_estruturado_preserva_dias_e_nao_supoem_domingo(self):
        specs=[{'dayOfWeek':['Monday','Tuesday','Wednesday','Thursday','Friday'],'opens':'08:00','closes':'18:00'},
            {'dayOfWeek':['Saturday'],'opens':'08:00','closes':'12:00'}]
        self.assertEqual(horario_publicado('Horário comercial',specs),'seg-sex 08h-18h; sáb 08h-12h')
        with self.assertRaises(ValueError):horario_publicado('até as 22h',[])
    def test_abreviacao_depende_do_texto_atual_e_nao_do_id(self):
        d=self.principal['dados'];d.update(id=216,hours='07:00 até às 22:00 de segunda feira à sexta feira; 07:00 até às 13:00 aos sábados.',priceKwh=1.7,maxReportedPower=30)
        self.assertEqual(preparar_registro(self.principal)['horario_funcionamento'],'Seg-sex 07h-22h; sáb 07h-13h')
        d['hours']='Seg-sex 09h-17h'
        self.assertEqual(preparar_registro(self.principal)['horario_funcionamento'],'Seg-sex 09h-17h')
    def test_endereco_gps_nao_substitui_logradouro(self):
        self.principal['dados']['address']='Coordenadas GPS (-7.12,-34.85) - Centro, João Pessoa - PB, Brasil'
        with self.assertRaisesRegex(ValueError,'Logradouro'):preparar_registro(self.principal)
    def test_multiplas_fichas_nao_sao_escolhidas_por_conveniencia(self):
        from scripts.complementar_eletropostos import selecionar
        outra=copy.deepcopy(self.fonte);outra['url']=outra['url'].replace('/exemplo/','/outro/')
        r=selecionar([self.principal],[self.fonte,outra])
        self.assertEqual(r['fontes_por_id'],{});self.assertEqual(r['decisoes'][0]['estado'],'identidade_nao_unica')
    def test_ficha_conflitante_nao_e_descartada_para_aproveitar_a_outra(self):
        from scripts.complementar_eletropostos import selecionar
        self.principal['dados']['priceKwh']=1.7
        outra=copy.deepcopy(self.fonte);outra['url']=outra['url'].replace('/exemplo/','/outro/')
        outra['ld'][0]['additionalProperty'][0]['value']=2
        r=selecionar([self.principal],[self.fonte,outra])
        self.assertEqual(r['fontes_por_id'],{});self.assertEqual(r['decisoes'][0]['estado'],'divergencia')


if __name__=='__main__':unittest.main()
