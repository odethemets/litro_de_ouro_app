import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from scripts.capturar_eletropostos_planilha import extrair,ler_planilha


class CapturaPlanilhaTests(unittest.TestCase):
    def planilha(self,pasta,url,extra=''):
        arquivo=Path(pasta)/'fonte.xlsx'
        with ZipFile(arquivo,'w') as z:
            z.writestr('xl/worksheets/sheet1.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"/><row r="2"><c r="B2" t="inlineStr"><is><t>Exemplo</t></is></c><c r="L2" t="inlineStr"><is><t>'+url+'</t></is></c>'+extra+'</row></sheetData></worksheet>')
        return arquivo
    def test_ler_linha_com_celula_vazia_sem_executar_conteudo(self):
        with tempfile.TemporaryDirectory() as pasta:
            p=self.planilha(pasta,'https://carregados.com.br/estacoes/exemplo-123','<c r="O2" t="inlineStr"/>')
            linhas=ler_planilha(p)
        self.assertEqual(len(linhas),1);self.assertIsNone(linhas[0]['campos_planilha']['O'])
    def test_formula_nao_e_usada_como_dado_validado(self):
        with tempfile.TemporaryDirectory() as pasta:
            p=self.planilha(pasta,'https://carregados.com.br/estacoes/exemplo-123','<c r="O2"><f>1+1</f><v>2</v></c>')
            with self.assertRaises(ValueError):ler_planilha(p)
    def test_url_fora_do_diretorio_permitido_e_recusada(self):
        with tempfile.TemporaryDirectory() as pasta:
            with self.assertRaises(ValueError):ler_planilha(self.planilha(pasta,'https://outro.invalid/123'))
    def test_json_publico_e_decodificado_sem_executar_script_e_sem_dados_do_dono(self):
        dados=[{'_1':6,'_2':7,'_3':8,'_4':9,'_5':10,'_11':12},'latitude','longitude','name','stations','id',-7.1,-34.8,'Exemplo',[],123,'ownerEmail','pessoa@example.invalid']
        html='<script>throw new Error("não executar");</script><script>window.__reactRouterContext.streamController.enqueue('+json.dumps(json.dumps(dados))+');</script>'
        resultado=extrair(html)
        self.assertEqual(resultado['id'],123);self.assertEqual(resultado['latitude'],-7.1)
        self.assertNotIn('ownerEmail',resultado)
        for acesso in ('Público','Restrito'):
            with self.subTest(acesso=acesso):
                self.assertEqual(extrair('<div>Acesso</div><div>'+acesso+'</div>'+html)['acesso_publicado'],acesso)
        self.assertIsNone(resultado['acesso_publicado'])


if __name__=='__main__':unittest.main()
