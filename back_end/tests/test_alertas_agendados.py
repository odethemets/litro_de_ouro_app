"""Configuração/execução simuladas: nenhum banco ou GitHub acessado."""
import importlib.util
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

SPEC = importlib.util.spec_from_file_location(
    "alertas_agendados",
    Path(__file__).resolve().parents[1]
    / "scripts/rodar_alertas_agendados.py",
)

if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Não foi possível carregar o executor de alertas.")

cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)


class AlertasAgendadosTests(unittest.TestCase):
    def env(self, **extras):
        return dict(
            DATABASE_URL="url-sintetica-nao-conectada",
            ALERTAS_BANCO_ESPERADO="dev",
            **extras,
        )

    def test_configuracao_incompleta_nao_executa(self):
        executar = Mock()

        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main({}, executar), 2)

        executar.assert_not_called()

    def test_padrao_somente_diagnostica(self):
        executar = Mock(return_value=SimpleNamespace(returncode=0))

        self.assertEqual(cli.main(self.env(), executar), 0)

        args, kwargs = executar.call_args

        self.assertNotIn("--uma-rodada", args[0])
        self.assertNotIn("--continuo", args[0])
        self.assertIn("100", args[0])

        self.assertEqual(
            kwargs["env"]["DATABASE_URL"],
            self.env()["DATABASE_URL"],
        )

    def test_processamento_explicito_e_falha_propagada(self):
        executar = Mock(return_value=SimpleNamespace(returncode=2))

        self.assertEqual(
            cli.main(
                self.env(ALERTAS_PROCESSAR="true"),
                executar,
            ),
            2,
        )

        self.assertIn("--uma-rodada", executar.call_args.args[0])

    def test_modo_invalido_nao_executa(self):
        executar = Mock()

        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                cli.main(
                    self.env(ALERTAS_PROCESSAR="sim"),
                    executar,
                ),
                2,
            )

        executar.assert_not_called()

    def test_ca_temporaria_preservada_e_removida(self):
        arquivos = []

        def executar(_comando, **kwargs):
            arquivo = Path(kwargs["env"]["DB_SSL_CA"])

            self.assertEqual(arquivo.read_text(), "CA-SINTETICA")

            if os.name == "posix":
                self.assertEqual(
                    arquivo.stat().st_mode & 0o777,
                    0o600,
                )

            self.assertNotIn("ALERTAS_DB_CA_PEM", kwargs["env"])
            arquivos.append(arquivo)

            return SimpleNamespace(returncode=0)

        env = self.env(ALERTAS_DB_CA_PEM="CA-SINTETICA")

        self.assertEqual(cli.main(env, executar), 0)
        self.assertFalse(arquivos[0].exists())
        self.assertEqual(env["ALERTAS_DB_CA_PEM"], "CA-SINTETICA")

    def test_erro_do_processo_nao_expoe_mensagem(self):
        saida = io.StringIO()

        with redirect_stdout(saida):
            self.assertEqual(
                cli.main(
                    self.env(),
                    Mock(side_effect=OSError("conteudo-privado")),
                ),
                2,
            )

        self.assertNotIn("conteudo-privado", saida.getvalue())

    def test_dependencias_declaradas_carregam_executor_sem_flask(self):
        raiz = Path(__file__).resolve().parents[1]

        pacotes = {
            "pymysql": "pymysql",
            "python-dotenv": "dotenv",
        }

        requisitos = (
            raiz / "requirements-alertas.txt"
        ).read_text().splitlines()

        with TemporaryDirectory(prefix="ldo-alertas-imports-") as pasta:
            for linha in requisitos:
                linha = linha.strip()

                if not linha or linha.startswith("#"):
                    continue

                nome = pacotes[linha.split("==", 1)[0].lower()]
                spec = importlib.util.find_spec(nome)

                self.assertIsNotNone(
                    spec,
                    f"Instale requirements-alertas.txt: {nome}",
                )

                if spec is None or not spec.submodule_search_locations:
                    self.fail("Pacote sem diretório importável.")

                shutil.copytree(
                    next(iter(spec.submodule_search_locations)),
                    Path(pasta) / nome,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )

            # -I -S impede uso acidental de dependências globais.
            programa = """
import importlib.util
import os
import sys
from unittest.mock import patch

sys.path[:0] = sys.argv[1:3]

import pymysql
import dotenv
from services.database import load_config

with patch.object(dotenv, 'load_dotenv', return_value=False):
    with patch.dict(
        os.environ,
        dict(
            DB_HOST='localhost',
            DB_PORT='3306',
            DB_USER='teste',
            DB_PASSWORD='sintetica',
            DB_NAME='dev',
        ),
        clear=True,
    ):
        assert load_config().database == 'dev'

spec = importlib.util.spec_from_file_location(
    'executor_cli',
    sys.argv[3],
)
modulo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modulo)

conectar, processar = modulo.dependencias()

assert callable(conectar) and callable(processar)
assert 'flask' not in sys.modules

print('dependencias_ok_sem_conexao')
"""

            resultado = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-c",
                    programa,
                    pasta,
                    str(raiz),
                    str(raiz / "scripts/executar_alertas.py"),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

            self.assertEqual(
                resultado.returncode,
                0,
                resultado.stderr,
            )

            self.assertEqual(
                resultado.stdout.strip(),
                "dependencias_ok_sem_conexao",
            )


if __name__ == "__main__":
    unittest.main()