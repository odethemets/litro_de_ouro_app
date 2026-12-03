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
