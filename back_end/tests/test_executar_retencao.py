"""CLI usa prévia como padrão e não remove fora da pasta de backups."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from scripts import executar_retencao as cli, rodar_retencao as runner


class CliTests(unittest.TestCase):
    def test_previa_local_nunca_chama_remocao(self):
        with tempfile.TemporaryDirectory() as pasta, patch.object(cli,'ROOT',Path(pasta)), patch.object(cli.retencao,'aplicar_backup') as remover:
            backups=Path(pasta)/'backups'; backups.mkdir()
            saida=Path(pasta)/'resultado.json'
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--backups-dir',str(backups),'--saida',str(saida)]),0)
            self.assertFalse(remover.called); self.assertFalse(json.loads(saida.read_text())['aplicar'])
    def test_diretorio_externo_recusado(self):
        with tempfile.TemporaryDirectory() as pasta, patch.object(cli,'ROOT',Path(pasta)), patch.object(cli.retencao,'aplicar_backup') as remover:
            saida=Path(pasta)/'resultado.json'
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--aplicar','--backups-dir',pasta,'--saida',str(saida)]),2)
            self.assertFalse(remover.called)
    def test_imagens_aplicacao_exige_banco_explicito(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(['--imagens','--aplicar','--saida','nao-criado.json'])
    def test_runner_previa_e_ca_temporaria(self):
        vistos=[]
        env={'DATABASE_URL':'mysql://offline','DROPBOX_TOKEN':'somente-sintetico',
             'RETENCAO_BANCO_ESPERADO':'ensaio','RETENCAO_DB_CA_PEM':'CA-SINTETICA'}
        def executar(args,**kwargs):
            vistos.append((args,kwargs)); self.assertNotIn('--aplicar',args)
            self.assertTrue(Path(kwargs['env']['DB_SSL_CA']).exists())
            self.assertNotIn('RETENCAO_DB_CA_PEM',kwargs['env'])
            return SimpleNamespace(returncode=0)
        self.assertEqual(runner.main(env,executar),0)
        self.assertFalse(Path(vistos[0][1]['env']['DB_SSL_CA']).exists())
    def test_runner_so_aplica_modo_explicito(self):
        def executar(args,**_):
            self.assertIn('--aplicar',args); return SimpleNamespace(returncode=0)
        self.assertEqual(runner.main({'DATABASE_URL':'offline','DROPBOX_TOKEN':'sintetico',
            'RETENCAO_BANCO_ESPERADO':'ensaio','RETENCAO_APLICAR':'true'},executar),0)
    def test_configuracao_ausente_nao_inicia_processo(self):
        with patch('subprocess.run') as executar, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main({},executar),2)
        self.assertFalse(executar.called)


if __name__=='__main__': unittest.main()
