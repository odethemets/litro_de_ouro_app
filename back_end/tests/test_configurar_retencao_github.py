from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlsplit,unquote
from scripts.configurar_retencao_github import url_banco,main
from services.database import DatabaseConfig


class ConfiguracaoRetencaoTests(unittest.TestCase):
    def test_url_preserva_caracteres_especiais_sem_ambiguidade(self):
        cfg=DatabaseConfig('host.example.invalid',4000,'usuario+teste','senha@:#/?','litro_de_ouro')
        partes=urlsplit(url_banco(cfg))
        self.assertEqual(unquote(partes.username or ''),cfg.user)
        self.assertEqual(unquote(partes.password or ''),cfg.password)
        self.assertEqual(partes.hostname,cfg.host);self.assertEqual(partes.port,cfg.port)
    def test_previa_nao_expoe_credencial_nem_conecta(self):
        with tempfile.TemporaryDirectory() as pasta:
            perfil=Path(pasta)/'perfil.env';rel=Path(pasta)/'resultado.json'
            perfil.write_text('DB_HOST=host-sintetico.invalid\nDB_PORT=4000\nDB_USER=pessoa-sintetica\nDB_PASSWORD=senha-privada-sintetica\nDB_NAME=litro_de_ouro\n',encoding='utf-8')
            out=io.StringIO()
            with redirect_stdout(out):codigo=main(['--env-file',str(perfil),'--somente-banco','--relatorio',str(rel)])
            self.assertEqual(codigo,0)
            self.assertNotIn('senha-privada',out.getvalue()+rel.read_text(encoding='utf-8'))
            self.assertEqual(json.loads(out.getvalue())['nomes_secrets'],['RETENCAO_DATABASE_URL'])


if __name__=='__main__':unittest.main()
