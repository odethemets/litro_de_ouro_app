"""API simulada e bytes reais; sem Overpass ou banco."""
from contextlib import redirect_stdout
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
from typing import Any
import unittest
from unittest.mock import Mock, patch
import subprocess

from scripts import validar_fonte_arquivada_osm as cli
from services.validacao_fonte_osm import ErroCaptura
from test_captura_osm_local import fonte


class FonteArquivadaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name)
        self.agora = datetime(2026, 12, 1, 22, tzinfo=timezone.utc)
        self.env = dict(OSM_FONTE_RUN_ID='101', OSM_FONTE_ARTEFATO_ID='202',
                        OSM_FONTE_SHA256='a' * 64, GITHUB_REPOSITORY='equipe/projeto')
        self.meta: dict[str, Any] = dict(id=202, name='osm-fonte-101-1', expired=False,
            size_in_bytes=5000, workflow_run=dict(id=101, head_sha='b' * 40))
        self.run: dict[str, Any] = dict(id=101, status='completed', conclusion='success',
            head_branch='main', run_attempt=1, head_sha='b' * 40,
            repository=dict(full_name='equipe/projeto'), head_repository=dict(full_name='equipe/projeto'))
        self.api = Mock(side_effect=lambda _env, path: copy.deepcopy(
            self.meta if path == '/actions/artifacts/202' else self.run))

    def origem(self):
        return cli.conferir_origem(self.env, self.api)

    def arquivos(self, dados=None):
        raw = (json.dumps(fonte(self.agora) if dados is None else dados) + '\n').encode()
        self.sha = hashlib.sha256(raw).hexdigest()
        self.env['OSM_FONTE_SHA256'] = self.sha
        self.env['OSM_FONTE_ARQUIVO'] = str(self.pasta / 'fonte.json')
        (self.pasta / 'fonte.json').write_bytes(raw)
        (self.pasta / 'manifesto.json').write_text(json.dumps(dict(status='ok', sha256={'fonte.json':self.sha})))
        (self.pasta / 'relatorio.json').write_text(json.dumps(dict(status='ok', sha256_fonte=self.sha,
            mysql_consultado=False, gravacao_banco_habilitada=False)))
        return self.pasta / 'fonte.json'

    def test_origem_valida_e_tentativa_exata(self):
        r = self.origem()
        self.assertEqual((r['run_id'], r['artefato_id'], r['tentativa']), (101, 202, 1))
        self.assertEqual(self.api.call_args_list[1].args[1], '/actions/runs/101/attempts/1')
        self.assertEqual(r['sha256_fonte'], 'a' * 64)

    def test_nome_canonico_do_repositorio_tambem_e_aceito(self):
        self.run['repository'] = self.run['head_repository'] = 'equipe/projeto'
        self.assertEqual(self.origem()['status'], 'ok')

    def test_ids_incompletos_ou_arbitrarios_nao_chamam_api(self):
        for valor in ('', '0', '-1', '../outro', '1?token=x', '9' * 21):
            with self.subTest(valor=valor):
                self.env['OSM_FONTE_RUN_ID'] = valor
                with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()
        self.api.assert_not_called()

    def test_hash_invalido_nao_chama_api(self):
        self.env['OSM_FONTE_SHA256'] = 'hash-incompleto'
        with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()
        self.api.assert_not_called()

    def test_repositorio_invalido_nao_chama_api(self):
        self.env['GITHUB_REPOSITORY'] = '../outro/projeto'
        with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()
        self.api.assert_not_called()

    def test_artefato_expirado_ou_com_identidade_divergente(self):
        original = copy.deepcopy(self.meta)
        for campo, valor in (('id', 303), ('expired', True), ('expired', None),
                             ('size_in_bytes', 0), ('size_in_bytes', True),
                             ('size_in_bytes', 33 * 1024 * 1024), ('workflow_run', dict(id=999))):
            with self.subTest(campo=campo, valor=valor):
                self.meta = dict(copy.deepcopy(original), **{campo:valor})
                with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()

    def test_backup_e_artefato_de_outro_run_nao_sao_fontes(self):
        for nome in ('osm-backup-101-1', 'osm-fonte-999-1', 'osm-fonte-101-0', 123):
            with self.subTest(nome=nome):
                self.meta['name'] = nome
                with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()

    def test_execucao_sem_sucesso_ou_fora_da_main_e_recusada(self):
        original = copy.deepcopy(self.run)
        for campo, valor in (('id', 999), ('status', 'in_progress'), ('conclusion', 'failure'),
                             ('head_branch', 'outra'), ('run_attempt', 2)):
            with self.subTest(campo=campo):
                self.run = dict(copy.deepcopy(original), **{campo:valor})
                with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()

    def test_fork_e_repositorio_divergente_sao_recusados(self):
        for campo in ('repository', 'head_repository'):
            original = self.run[campo]
            self.run[campo] = dict(full_name='terceiro/projeto')
            with self.subTest(campo=campo), self.assertRaises(cli.FonteArquivadaInvalida): self.origem()
            self.run[campo] = original

    def test_commit_divergente_entre_artefato_e_execucao(self):
        self.meta['workflow_run']['head_sha'] = 'c' * 40
        with self.assertRaises(cli.FonteArquivadaInvalida): self.origem()

    def test_bytes_validos_preservam_hash_e_origem_temporal(self):
        arquivo = self.arquivos()
        r = cli.conferir_conteudo(arquivo, self.sha, self.agora)
        self.assertEqual(r['sha256_fonte'], self.sha)
        self.assertEqual(r['data_base_fonte_utc'], self.agora.isoformat())
        self.api.assert_not_called()

    def test_bytes_alterados_sao_recusados(self):
        arquivo = self.arquivos()
        arquivo.write_bytes(arquivo.read_bytes() + b' ')
        with self.assertRaisesRegex(cli.FonteArquivadaInvalida, 'bytes_divergem'):
            cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_fonte_arquivada_antiga_continua_sendo_recusada(self):
        arquivo = self.arquivos(fonte(self.agora - timedelta(days=31)))
        with self.assertRaises(ErroCaptura): cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_fonte_futura_continua_sendo_recusada(self):
        arquivo = self.arquivos(fonte(self.agora + timedelta(seconds=301)))
        with self.assertRaises(ErroCaptura): cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_municipio_divergente_continua_sendo_recusado(self):
        dados = fonte(self.agora)
        dados['elements'][0]['tags']['IBGE:GEOCODIGO'] = 'outro'
        arquivo = self.arquivos(dados)
        with self.assertRaises(ErroCaptura): cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_manifesto_divergente_e_recusado(self):
        arquivo = self.arquivos()
        (self.pasta / 'manifesto.json').write_text(json.dumps(dict(status='ok', sha256={'fonte.json':'c'*64})))
        with self.assertRaises(cli.FonteArquivadaInvalida): cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_relatorio_de_aplicacao_ou_captura_falha_e_recusado(self):
        arquivo = self.arquivos()
        for alteracao in (dict(status='falha'), dict(mysql_consultado=True),
                          dict(gravacao_banco_habilitada=True), dict(sha256_fonte='c'*64)):
            r = dict(status='ok', sha256_fonte=self.sha, mysql_consultado=False, gravacao_banco_habilitada=False)
            r.update(alteracao)
            (self.pasta / 'relatorio.json').write_text(json.dumps(r))
            with self.subTest(alteracao=alteracao), self.assertRaises(cli.FonteArquivadaInvalida):
                cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_cli_registra_origem_sem_expor_token(self):
        self.env['GITHUB_API_TOKEN'] = 'segredo-sintetico'
        saida = self.pasta / 'origem.json'
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = cli.main(['--fase','origem','--saida',str(saida)], self.env, self.api)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(saida.read_text())['artefato_id'], 202)
        self.assertNotIn('segredo-sintetico', saida.read_text() + stdout.getvalue())

    def test_cli_nao_sobrescreve_origem_existente(self):
        saida = self.pasta / 'origem.json'
        saida.write_text('preservar')
        with redirect_stdout(io.StringIO()):
            code = cli.main(['--fase','origem','--saida',str(saida)], self.env, self.api)
        self.assertEqual(code, 2)
        self.assertEqual(saida.read_text(), 'preservar')

    def test_cli_erro_api_nao_expoe_mensagem_privada(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = cli.main(['--fase','origem','--saida',str(self.pasta/'origem.json')],
                            self.env, Mock(side_effect=RuntimeError('segredo-privado')))
        self.assertEqual(code, 2)
        self.assertNotIn('segredo-privado', stdout.getvalue())
        self.assertFalse((self.pasta/'origem.json').exists())

    def test_cli_conteudo_nao_consulta_api(self):
        self.arquivos(fonte(datetime.now(timezone.utc)))
        with redirect_stdout(io.StringIO()):
            code = cli.main(['--fase','conteudo'], self.env, self.api)
        self.assertEqual(code, 0)
        self.api.assert_not_called()

    def test_manifesto_atual_e_legado_preservam_o_mesmo_hash(self):
        arquivo = self.arquivos()
        for manifesto in ({'arquivos': {'fonte.json': self.sha}},
                          {'status': 'ok', 'arquivos': {'fonte.json': self.sha}},
                          {'status': 'ok', 'sha256': {'fonte.json': self.sha},
                           'arquivos': {'fonte.json': self.sha}}):
            with self.subTest(manifesto=manifesto):
                (self.pasta/'manifesto.json').write_text(json.dumps(manifesto))
                self.assertEqual(cli.conferir_conteudo(arquivo, self.sha, self.agora)['sha256_fonte'], self.sha)

    def test_manifestos_conflitantes_incompletos_ou_com_falha_sao_recusados(self):
        arquivo = self.arquivos()
        casos = [None, [], {}, {'sha256': {'fonte.json': self.sha}},
                 {'arquivos': {}}, {'arquivos': None},
                 {'arquivos': {'fonte.json': 'c'*64}},
                 {'status': 'falha', 'arquivos': {'fonte.json': self.sha}},
                 {'status': None, 'arquivos': {'fonte.json': self.sha}},
                 {'status': 'ok', 'arquivos': {'fonte.json': self.sha}, 'sha256': {'fonte.json': 'c'*64}},
                 {'status': 'ok', 'arquivos': {'fonte.json': 'c'*64}, 'sha256': {'fonte.json': self.sha}}]
        for manifesto in casos:
            with self.subTest(manifesto=manifesto):
                (self.pasta/'manifesto.json').write_text(json.dumps(manifesto))
                with self.assertRaises(cli.FonteArquivadaInvalida):
                    cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_chaves_repetidas_no_manifesto_ou_relatorio_sao_recusadas(self):
        arquivo = self.arquivos()
        for nome in ('manifesto.json', 'relatorio.json'):
            with self.subTest(arquivo=nome):
                self.arquivos()
                destino = self.pasta/nome
                original = destino.read_text()
                destino.write_text('{"status":"falha",' + original[1:])
                with self.assertRaisesRegex(cli.FonteArquivadaInvalida, 'chave_repetida'):
                    cli.conferir_conteudo(arquivo, self.sha, self.agora)

    def test_artefato_do_capturador_real_e_aceito_sem_adaptar_manifesto(self):
        """Exercita produtor e consumidor reais com apenas o HTTP simulado."""
        from scripts import capturar_osm_local as produtor
        destino = self.pasta/'captura'
        raw = (json.dumps(fonte())+'\n').encode()

        def transportar(argv, **opcoes):
            Path(argv[argv.index('--output')+1]).write_bytes(raw)
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps({
                'response_code':200, 'http_version':'1.1', 'ssl_verify_result':0,
                'remote_ip':'192.0.2.1', 'time_total':1,
            }))

        with patch.dict('os.environ', {'GITHUB_OUTPUT': ''}), redirect_stdout(io.StringIO()):
            self.assertEqual(produtor.main(['--saida', str(destino)], executar=transportar), 0)
        manifesto_antes = (destino/'manifesto.json').read_bytes()
        resultado = cli.conferir_conteudo(destino/'fonte.json', hashlib.sha256(raw).hexdigest())
        self.assertEqual(resultado['sha256_fonte'], hashlib.sha256(raw).hexdigest())
        self.assertEqual((destino/'fonte.json').read_bytes(), raw)
        self.assertEqual((destino/'manifesto.json').read_bytes(), manifesto_antes)
        self.api.assert_not_called()


if __name__ == '__main__': unittest.main()
