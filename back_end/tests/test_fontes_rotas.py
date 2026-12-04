import copy,hashlib,json,unittest
from datetime import datetime,timedelta,timezone
from services.fontes_rotas import TIPO,combinar_rotas,ler_captura,ler_rotas
from services.deduplicacao_eletropostos import preparar_registro
from scripts.complementar_rotas import selecionar


class RotasTests(unittest.TestCase):
    def setUp(self):
        self.agora=datetime.now(timezone.utc)
        self.p={'status':'ok','html_sha256':'a'*64,'dados':{'id':1,'name':'Ative Charge Academia Exemplo','address':'Rua Exemplo, 14 - Centro, João Pessoa - PB, Brasil',
            'latitude':-7.12,'longitude':-34.85,'hours':'24h','priceKwh':None,'acesso_publicado':'Público','enabled':True,
            'maxReportedPower':40,'stations':[{'outlets':[{'connectorName':'CCS2'}]}]}}
        self.r={'id':42,'name':'Ative Charge Academia Exemplo','address':'Rua Exemplo, 14','lat':-7.12,'lng':-34.85,
            'isOperational':True,'comingSoon':False,'underRepair':False,'permanentlyClosed':False,'hasLiveData':True,
            'liveStatus':'available','hours':'Todos os dias 24h','open247':False,'pricePerKwh':1.69,
            'livePricing':{'perKwh':1.69,'currency':'BRL','sessionFee':1.99}}
        self.f={'tipo_fonte':TIPO,'status':'ok','http':200,'url':'https://rotas.ninja/carregador/42-academia-exemplo',
            'html_sha256':'b'*64,'consultado_em_utc':self.agora.isoformat(),'registro':self.r}
    def test_tarifa_com_origem_sem_executar_script_e_sem_preco_observado(self):
        bruto=('<script>window.__INITIAL_CHARGER__='+json.dumps(self.r)+';</script><script>alert(1)</script>').encode()
        meta={**self.f,'html_sha256':hashlib.sha256(bruto).hexdigest()}
        fonte=ler_captura(bruto,meta)
        antes=copy.deepcopy(self.p);prova=combinar_rotas(self.p,fonte,agora=self.agora)
        self.assertEqual(prova['campos'],{'tarifa':1.69});self.assertEqual(self.p,antes)
        registro=preparar_registro({**self.p,'fonte_adicional':fonte})
        self.assertIsNone(registro['referencia_kwh'])
        self.assertEqual(registro['proveniencia_complementar']['fontes_adicionais'][0]['tipo_fonte'],TIPO)
    def test_horario_vinte_quatro_horas_com_flag_falsa_nao_e_inventado(self):
        self.p['dados']['hours']=None
        prova=combinar_rotas(self.p,self.f,agora=self.agora)
        self.assertNotIn('horario',prova['campos'])
        self.assertIn('horario',prova['fontes_adicionais'][0]['campos_ignorados'])
        with self.assertRaisesRegex(ValueError,'Horário'):preparar_registro({**self.p,'fonte_adicional':self.f})
    def test_intervalo_diario_explicito_e_flag_consistente(self):
        self.r.update(hours='Todos os dias das  06h às 20h')
        self.assertEqual(ler_rotas(self.f,self.agora)['horario'],'Diário 06h-20h')
        self.r['open247']=True
        self.assertIsNone(ler_rotas(self.f,self.agora)['horario'])
    def test_combina_duas_fontes_sem_perder_a_proveniencia_anterior(self):
        anterior={'campos':{'horario':'24h'},'fonte':{'url':'https://vatts.com.br/exemplo'}}
        prova=combinar_rotas(self.p,self.f,anterior,self.agora)
        self.assertEqual(prova['campos'],{'horario':'24h','tarifa':1.69})
        self.assertEqual(prova['fonte'],anterior['fonte']);self.assertEqual(anterior['campos'],{'horario':'24h'})
    def test_conflito_com_complemento_ja_revisado_bloqueia(self):
        with self.assertRaisesRegex(ValueError,'divergentes'):
            combinar_rotas(self.p,self.f,{'campos':{'tarifa':1.39}},self.agora)
    def test_tarifa_principal_conflitante_bloqueia(self):
        self.p['dados']['priceKwh']=2
        with self.assertRaisesRegex(ValueError,'Tarifas'):combinar_rotas(self.p,self.f,agora=self.agora)
    def test_identidade_endereco_e_distancia_nao_sao_relaxados(self):
        for campo,valor in [('name','Outra Academia'),('address','Rua Outra, 15'),('lat',-7.13)]:
            f=copy.deepcopy(self.f);f['registro'][campo]=valor
            with self.subTest(campo=campo),self.assertRaises(ValueError):combinar_rotas(self.p,f,agora=self.agora)
    def test_fonte_nao_sobrepoe_restricao_de_acesso_ou_manutencao(self):
        self.p['dados']['acesso_publicado']='Restrito'
        with self.assertRaisesRegex(ValueError,'Acesso'):combinar_rotas(self.p,self.f,agora=self.agora)
        self.p['dados']['acesso_publicado']='Público';self.r['underRepair']=True
        with self.assertRaisesRegex(ValueError,'disponibilidade'):combinar_rotas(self.p,self.f,agora=self.agora)
    def test_rejeita_fonte_antiga_identificador_dominio_e_preco_nao_finito(self):
        for campo,valor in [('consultado_em_utc',(self.agora-timedelta(days=3)).isoformat()),('url','https://outro.invalid/carregador/42-academia-exemplo')]:
            f=copy.deepcopy(self.f);f[campo]=valor
            with self.subTest(campo=campo),self.assertRaises(ValueError):ler_rotas(f,self.agora)
        for campo,valor in [('id',43),('pricePerKwh',2)]:
            f=copy.deepcopy(self.f);f['registro'][campo]=valor
            with self.subTest(campo=campo),self.assertRaises(ValueError):ler_rotas(f,self.agora)
        self.r['livePricing']['perKwh']=float('nan')
        with self.assertRaises(ValueError):ler_rotas(self.f,self.agora)
    def test_ficha_sem_dados_ao_vivo_nao_ganha_tarifa_padrao(self):
        self.r.update(hasLiveData=False,livePricing=None,pricePerKwh=None)
        with self.assertRaises(ValueError):ler_rotas(self.f,self.agora)
    def test_hash_ou_script_duplicado_ou_codigo_adicional_sao_recusados(self):
        valido='<script>window.__INITIAL_CHARGER__='+json.dumps(self.r)+';</script>'
        for texto in (valido+valido,valido.replace(';</script>',';fetch("/x")</script>')):
            bruto=texto.encode();meta={**self.f,'html_sha256':hashlib.sha256(bruto).hexdigest()}
            with self.assertRaises(ValueError):ler_captura(bruto,meta)
        with self.assertRaisesRegex(ValueError,'Hash'):ler_captura(valido.encode(),self.f)
    def test_duas_fichas_possiveis_nao_sao_escolhidas(self):
        outra=copy.deepcopy(self.f);outra['url']=outra['url'].replace('/42-','/43-');outra['registro']['id']=43
        r=selecionar([self.p],[self.f,outra])
        self.assertFalse(r['fontes_por_id']);self.assertEqual(r['decisoes'][0]['estado'],'identidade_nao_unica')
        with self.assertRaisesRegex(ValueError,'repetida'):selecionar([self.p],[self.f,self.f])
    def test_json_repetido_e_booleano_na_tarifa_nao_sao_aceitos(self):
        bruto=b'<script>window.__INITIAL_CHARGER__={"id":42,"id":43};</script>'
        with self.assertRaisesRegex(ValueError,'repetida'):ler_captura(bruto,{**self.f,'html_sha256':hashlib.sha256(bruto).hexdigest()})
        self.r['livePricing']['perKwh']=1;self.r['pricePerKwh']=True
        with self.assertRaises(ValueError):ler_rotas(self.f,self.agora)
    def test_nao_ignora_ficha_conflitante_para_usar_outra(self):
        outra=copy.deepcopy(self.f);outra['url']=outra['url'].replace('/42-','/43-');outra['registro']['id']=43
        self.p['dados']['priceKwh']=1.69;self.p['dados']['hours']=None
        for f in (self.f,outra):f['registro'].update(hours='Todos os dias das 06h às 20h')
        outra['registro'].update(pricePerKwh=2,livePricing={'perKwh':2,'currency':'BRL'})
        r=selecionar([self.p],[self.f,outra])
        self.assertFalse(r['fontes_por_id']);self.assertEqual(r['decisoes'][0]['estado'],'divergencia')


if __name__=='__main__':unittest.main()
