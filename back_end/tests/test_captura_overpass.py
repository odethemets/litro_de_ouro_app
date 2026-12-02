"""Contrato do workflow consumidor; transporte e fonte são testados no CLI real.

Substitui a extração AST de funções inline que deixaram de existir no workflow.
Não executa rede, banco ou GitHub.
"""
from pathlib import Path
import shlex
import unittest


ROOT = Path(__file__).resolve().parents[2]


class WorkflowCapturaTests(unittest.TestCase):
    def setUp(self):
        self.workflow = (ROOT / ".github/workflows/osm_fonte.yml").read_text(encoding="utf-8-sig")

    def test_workflow_invoca_capturador_compartilhado_sem_banco(self):
        """O comando publicado deve ser aceito pelo parser do mesmo CLI testado."""
        import sys
        sys.path.insert(0, str(ROOT / "back_end"))
        from scripts import capturar_osm_local as cli
        from unittest.mock import patch
        import io

        inicio = self.workflow.index("      - name: Consultar e validar a fonte municipal")
        bloco = self.workflow[inicio:].split("\n      - name:", 1)[0]
        comando = bloco.split("run: >-", 1)[1].split("\n\n", 1)[0]
        args = shlex.split(comando)
        self.assertEqual(args[:3], ["python", "-B", "scripts/capturar_osm_local.py"])
        self.assertEqual(args[3:], ["--saida", "relatorios/osm-fonte", "--contingencia"])
        # --help valida o parser sem criar pastas ou acessar rede.
        with patch("sys.stdout", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as erro:
                cli.main([*args[3:], "--help"])
        self.assertEqual(erro.exception.code, 0)

    def test_hash_e_artefato_preservam_contrato_dos_consumidores(self):
        self.assertIn("id: captura", self.workflow)
        self.assertIn("sha256_fonte: ${{ steps.captura.outputs.sha256_fonte }}", self.workflow)
        self.assertIn("value: ${{ jobs.fonte.outputs.sha256_fonte }}", self.workflow)
        self.assertIn("value: ${{ jobs.fonte.outputs.artefato_fonte }}", self.workflow)
        self.assertIn("name: osm-fonte-${{ github.run_id }}-${{ github.run_attempt }}", self.workflow)
        self.assertIn("back_end/relatorios/osm-fonte/fonte.json", self.workflow)
        self.assertIn("back_end/relatorios/osm-fonte/manifesto.json", self.workflow)
        self.assertIn("back_end/relatorios/osm-fonte/relatorio.json", self.workflow)

    def test_captura_sem_segredos_banco_ou_cron_proprio(self):
        self.assertNotIn("secrets.", self.workflow)
        self.assertNotIn("schedule:", self.workflow)
        self.assertIn("contents: read", self.workflow)
        self.assertIn("persist-credentials: false", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)
        self.assertIn("working-directory: back_end", self.workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
