"""Encaminhamentos e configuração segura; nenhuma migração ou fila real."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import migrar_banco, executar_alertas
from services.database import config_from_mapping, DatabaseConfigError


class EntradasTests(unittest.TestCase):
    def test_importar_migrador_raiz_nao_executa_migracao(self):
        with patch.object(migrar_banco, "main") as main, patch.object(migrar_banco, "get_db_connection") as banco:
            modulo = runpy.run_path(str(ROOT.parent / "migrar_banco.py"))
        main.assert_not_called()
        banco.assert_not_called()
        self.assertTrue(callable(modulo["main"]))

    def test_migrador_raiz_encaminha_argumentos_e_codigo_exato(self):
        modulo = runpy.run_path(str(ROOT.parent / "migrar_banco.py"))
        argumentos = ["--dry-run", "--banco", "ensaio", "--env-file", "arquivo-sintetico"]
        with patch.object(migrar_banco, "main", return_value=7) as main:
            self.assertEqual(modulo["main"](argumentos), 7)
        main.assert_called_once_with(argumentos)

    def test_help_raiz_funciona_fora_do_diretorio_do_projeto(self):
        with tempfile.TemporaryDirectory() as pasta:
            resultado = subprocess.run([sys.executable, "-B", str(ROOT.parent / "migrar_banco.py"), "--help"],
                                       cwd=pasta, capture_output=True, text=True, timeout=20)
        self.assertEqual(resultado.returncode, 0)
        self.assertIn("--env-file", resultado.stdout)

    def test_legado_alertas_importa_sem_processar_e_delega_rodada(self):
        with patch.object(executar_alertas, "main", return_value=9) as executar:
            modulo = runpy.run_path(str(ROOT / "scripts/processar_alertas.py"))
            executar.assert_not_called()
            self.assertEqual(modulo["main"](["--banco", "ensaio", "--limite", "3"]), 9)
        executar.assert_called_once_with(["--banco", "ensaio", "--limite", "3", "--uma-rodada"])

    def test_diagnostico_identifica_variaveis_sem_mostrar_valores(self):
        saida = io.StringIO()
        with patch.object(executar_alertas, "dependencias", return_value=(
            lambda **_: config_from_mapping({"DB_PASSWORD": "segredo-sintetico-nao-exibir"}),
            lambda *_: self.fail("Diagnóstico não pode processar"),
        )), redirect_stdout(saida):
            self.assertEqual(executar_alertas.main(["--banco", "ensaio"]), 2)
        dados = json.loads(saida.getvalue())
        self.assertEqual(dados["variaveis_configuracao"], ["DB_HOST", "DB_PORT", "DB_USER", "DB_NAME"])
        self.assertNotIn("segredo-sintetico", saida.getvalue())

    def test_url_invalida_informa_so_nome_da_variavel(self):
        with self.assertRaises(DatabaseConfigError) as erro:
            config_from_mapping({"DATABASE_URL": "valor-privado-sintetico"})
        self.assertEqual(erro.exception.variaveis, ("DATABASE_URL",))
        self.assertNotIn("valor-privado", str(erro.exception))


if __name__ == "__main__": unittest.main()
