"""Upload de totem simulado, sem revelar conteúdo de exceções do provedor."""
import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

from services.dropbox_services import upload_foto_totem


class DropboxTotemTests(unittest.TestCase):
    def executar(self, retorno=None, erro=None):
        cliente = MagicMock()
        cliente.sharing_create_shared_link.return_value = retorno
        cliente.sharing_create_shared_link.side_effect = erro
        saida = io.StringIO()
        with patch.dict(os.environ, {"DROPBOX_TOKEN": "token-simulado"}), patch(
            "services.dropbox_services.dropbox.Dropbox", return_value=cliente,
        ), redirect_stdout(saida):
            resultado = upload_foto_totem(io.BytesIO(b"imagem-simulada"), "foto.jpg")
        return resultado, saida.getvalue()

    def test_link_valido(self):
        retorno = MagicMock(url="https://exemplo.invalid/foto?dl=0")
        self.assertEqual(self.executar(retorno)[0], "https://exemplo.invalid/foto?raw=1")

    def test_resposta_ausente(self):
        self.assertIsNone(self.executar()[0])

    def test_erro_nao_expoe_detalhes(self):
        resultado, log = self.executar(erro=RuntimeError("detalhe-privado-simulado"))
        self.assertIsNone(resultado)
        self.assertIn("RuntimeError", log)
        self.assertNotIn("detalhe-privado", log)


if __name__ == "__main__":
    unittest.main()
