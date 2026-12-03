import copy
import unittest
from services.deduplicacao_eletropostos import confrontar,preparar_registro,endereco_catalogo


class DeduplicacaoTests(unittest.TestCase):
    def posto(self,**extra):
        return {'id':1,'nome':'Eletroposto PG Prime João Pessoa','cidade':'João Pessoa','uf':'PB',
            'endereco':'Av. Pres. Epitácio Pessoa, 2060','latitude':-7.12,'longitude':-34.85,**extra}
    def test_rede_renomeada_no_mesmo_endereco_nao_duplica(self):
        novo=self.posto(nome='Nova rede',endereco='Avenida Presidente Epitácio Pessoa, 2060')
        self.assertEqual(confrontar(novo,[self.posto()])[0]['estado'],'duplicado')
    def test_numero_distinto_e_distancia_grande_nao_sao_mesmo_local(self):
        novo=self.posto(nome='Outra empresa',endereco='Rua Outra, 500',latitude=-7.20)
        self.assertEqual(confrontar(novo,[self.posto()]),[])
    def test_mesmo_nome_com_local_divergente_fica_pendente(self):
        resultado=confrontar(self.posto(latitude=-7.125,endereco='Outra rua, 55'),[self.posto()])
        self.assertEqual(resultado[0]['estado'],'pendente')
    def test_proximidade_sem_identidade_nunca_insere_silenciosamente(self):
        resultado=confrontar(self.posto(nome='Outra rede',endereco='Outra rua, 55'),[self.posto()])
        self.assertEqual(resultado[0]['estado'],'pendente')
    def test_pg_prime_reconhecida_por_nome_e_localizacao(self):
        novo=self.posto(nome='Volvo - Concessionária PG Prime - João Pessoa',endereco='Av. Pres. Epitácio Pessoa, 2080')
        self.assertEqual(confrontar(novo,[self.posto()])[0]['estado'],'duplicado')
    def test_cidade_ausente_nao_esconde_cadastro_no_mesmo_local(self):
        self.assertEqual(confrontar(self.posto(),[self.posto(cidade='',uf='')])[0]['estado'],'duplicado')
    def test_endereco_igual_com_posicao_divergente_requer_revisao(self):
        self.assertEqual(confrontar(self.posto(latitude=-7.126),[self.posto()])[0]['estado'],'pendente')
    def test_apenas_nome_da_rede_nao_prova_mesmo_imovel(self):
        self.assertEqual(confrontar(self.posto(nome='VAPT',endereco='Rua B, 12'),[self.posto(nome='VAPT')])[0]['estado'],'pendente')
    def test_municipio_conflitante_com_ponto_proximo_nao_e_fundido(self):
        self.assertEqual(confrontar(self.posto(),[self.posto(cidade='Cabedelo')])[0]['motivo'],'municipio_divergente')
    def test_identificador_definitivo_tem_precedencia_sobre_vizinho(self):
        novo=self.posto(mapbox_id='manual:exemplo')
        atual=self.posto(mapbox_id='manual:exemplo')
        vizinho=self.posto(id=2,nome='Outra empresa',endereco='Rua B, 5')
        self.assertEqual([m['id'] for m in confrontar(novo,[vizinho,atual])],[1])
    def test_incompleto_ja_existente_e_identificado_sem_inventar_campos(self):
        from scripts.importar_eletropostos_planilha import classificar
        captura={'status':'ok','linha':2,'url':'https://carregados.com.br/estacoes/sintetica-12',
            'consultado_em_utc':'2026-12-03T00:00:00+00:00','dados':{'id':12,'name':'Empresa Exemplo',
            'address':'Rua X, 20 - Centro, João Pessoa - PB, Brasil','latitude':-7.12,'longitude':-34.85}}
        cat=[self.posto(nome='Empresa Exemplo',endereco='Rua X, 20')]
        novos,decisoes=classificar([captura],cat)
        self.assertEqual(novos,[]);self.assertEqual(decisoes[0]['estado'],'duplicado')
    def test_endereco_separa_bairro_sem_inventar(self):
        self.assertEqual(endereco_catalogo('Rua Tubal da Silva Brandão 33, Bancários, João Pessoa - Paraíba, 58051-240, Brasil'),('Rua Tubal da Silva Brandão 33','Bancários'))
        with self.assertRaises(ValueError): endereco_catalogo('Rua Exemplo, Maceió - AL')
    def test_nao_transforma_tarifa_externa_em_preco_observado(self):
        captura={'status':'ok','dados':{'id':12,'enabled':True,'latitude':-7.12,'longitude':-34.85,
            'name':'Estação sintética','address':'Rua X, 20 - Centro, João Pessoa - PB, Brasil','hours':'24h',
            'priceKwh':1.7,'stations':[{'killowatts':30,'outlets':[{'connectorName':'CCS2'}]}]}}
        self.assertIsNone(preparar_registro(captura)['referencia_kwh'])
        with self.assertRaises(ValueError): preparar_registro({**captura,'validacao_externa':{'estado':'divergente'}})
        for campo,valor in (('hours',None),('priceKwh',None),('stations',[]),('sourceUnderRepairAt','2026-12-03')):
            ruim=copy.deepcopy(captura);ruim['dados'][campo]=valor
            with self.assertRaises(ValueError): preparar_registro(ruim)


if __name__=='__main__':unittest.main()
