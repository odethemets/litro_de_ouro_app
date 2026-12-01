"""Diagnóstico de campos ausentes; nenhum banco ou segredo real utilizado."""
import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ARQUIVO = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "rodar_alertas_agendados.py"
)

SPEC = importlib.util.spec_from_file_location(
    "alertas_configuracao",
    ARQUIVO,
)

if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Não foi possível carregar o executor.")

cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)


class ConfiguracaoAlertasTests(unittest.TestCase):
    def conferir_ausentes(self, ambiente, esperados):
        executar = Mock()
        saida = io.StringIO()

        with redirect_stdout(saida):
            codigo = cli.main(ambiente, executar)

        self.assertEqual(codigo, 2)
        self.assertEqual(
            json.loads(saida.getvalue()),
            {
                "status": "configuracao_incompleta",
                "ausentes": esperados,
            },
        )
        executar.assert_not_called()

    def test_ambos_ausentes(self):
        self.conferir_ausentes(
            {},
            [
                "ALERTAS_DATABASE_URL",
                "ALERTAS_BANCO_ESPERADO",
            ],
        )

    def test_nome_do_banco_ausente_nao_expoe_conexao(self):
        self.conferir_ausentes(
            {
                "DATABASE_URL":
                    "conteudo-sintetico-que-nao-deve-aparecer",
            },
            ["ALERTAS_BANCO_ESPERADO"],
        )

    def test_conexao_ausente_nao_expoe_nome_do_banco(self):
        self.conferir_ausentes(
            {
                "ALERTAS_BANCO_ESPERADO": "destino-sintetico",
            },
            ["ALERTAS_DATABASE_URL"],
        )

    def test_espacos_sao_tratados_como_ausencia(self):
        self.conferir_ausentes(
            {
                "DATABASE_URL": " \t",
                "ALERTAS_BANCO_ESPERADO": " ",
            },
            [
                "ALERTAS_DATABASE_URL",
                "ALERTAS_BANCO_ESPERADO",
            ],
        )

    def test_configuracao_completa_preserva_diagnostico_sem_processamento(self):
        executar = Mock(
            return_value=SimpleNamespace(returncode=0),
        )
        saida = io.StringIO()

        with redirect_stdout(saida):
            codigo = cli.main(
                {
                    "DATABASE_URL": "conexao-sintetica",
                    "ALERTAS_BANCO_ESPERADO": "destino-sintetico",
                },
                executar,
            )

        self.assertEqual(codigo, 0)
        self.assertEqual(saida.getvalue(), "")
        self.assertNotIn(
            "--uma-rodada",
            executar.call_args.args[0],
        )


if __name__ == "__main__":
    unittest.main()