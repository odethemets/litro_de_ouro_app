"""Captura compartilhada e contrato do CLI do workflow; sem rede ou banco."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import format_datetime
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from scripts import capturar_fonte_osm as cli
from services import osm_service as osm
from services.operacao_osm import capturar_fonte
from services.validacao_fonte_osm import ErroCaptura, validar_fonte
from test_captura_osm_local import fonte


class Resposta:
    def __init__(self, corpo=None, bruto=None):
        self.bruto = json.dumps(fonte() if corpo is None else corpo).encode("utf-8") if bruto is None else bruto

    def __enter__(self): return self
    def __exit__(self, *_): return False
    def getcode(self): return 200
    def read(self, limite): return self.bruto[:limite]


def erro_http(status, espera=None):
    headers = Message()
    if espera is not None:
        headers["Retry-After"] = espera
    return HTTPError(osm.MIRRORS_PADRAO[0], status, "falha simulada", headers, io.BytesIO())


class DataFonteTests(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)

    def validar(self, valor):
        dados = fonte(self.agora)
        dados["osm3s"]["timestamp_osm_base"] = valor
        return validar_fonte(json.dumps(dados).encode("utf-8"), agora=self.agora)

    def test_recente_com_z_e_offset(self):
        data = self.agora - timedelta(minutes=1)
        for valor in (data.isoformat().replace("+00:00", "Z"), data.astimezone(timezone(timedelta(hours=-3))).isoformat()):
            with self.subTest(valor=valor):
                self.assertEqual(self.validar(valor)["data_base_fonte_utc"], data.isoformat())

    def test_limites_exatos(self):
        for idade in (-300, 30 * 86400):
            with self.subTest(idade=idade):
                self.assertTrue(self.validar((self.agora - timedelta(seconds=idade)).isoformat())["consulta_municipal_validada"])

    def test_rejeita_fora_da_janela(self):
        for idade in (-301, 30 * 86400 + 1):
            with self.subTest(idade=idade), self.assertRaises(ErroCaptura):
                self.validar((self.agora - timedelta(seconds=idade)).isoformat())

    def test_rejeita_data_ausente_ou_sem_fuso(self):
        for valor in (None, "2026-12-01T12:00:00"):
            with self.subTest(valor=valor), self.assertRaises(ErroCaptura):
                self.validar(valor)

    def test_rejeita_formato_invalido(self):
        with self.assertRaises(ErroCaptura):
            self.validar("data-invalida")


class CapturaOverpassTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"OSM_OVERPASS_URLS": ",".join(osm.MIRRORS_PADRAO)})
        env.start()
        self.addCleanup(env.stop)

    def test_sucesso_sem_repetir(self):
        with patch.object(osm, "urlopen", return_value=Resposta()) as abrir:
            self.assertEqual(osm.buscar_municipio(dormir=lambda _: self.fail("Espera indevida"))[1]["tentativas"], 1)
            self.assertEqual(abrir.call_count, 1)

    def test_502_usa_alternativo_preservando_requisicao(self):
        esperas = []
        with patch.object(osm, "urlopen", side_effect=[erro_http(502), Resposta()]) as abrir:
            osm.buscar_municipio(dormir=esperas.append)
        primeira, segunda = (chamada.args[0] for chamada in abrir.call_args_list)
        self.assertEqual(primeira.data, segunda.data)
        self.assertNotEqual(primeira.full_url, segunda.full_url)
        self.assertTrue(segunda.full_url.startswith("https://"))
        self.assertIn(segunda.full_url, osm.MIRRORS_PADRAO)
        self.assertEqual(esperas, [30])

    def test_tres_falhas_tem_limite(self):
        esperas = []
        with patch.object(osm, "urlopen", side_effect=erro_http(502)) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(tentativas=3, max_espera=60, dormir=esperas.append)
        self.assertEqual(abrir.call_count, 3)
        self.assertEqual(esperas, [30, 60])

    def test_400_nao_repete(self):
        with patch.object(osm, "urlopen", side_effect=erro_http(400)) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(dormir=lambda _: self.fail("Espera indevida"))
        self.assertEqual(abrir.call_count, 1)

    def test_timeout_de_leitura_usa_alternativo(self):
        with patch.object(osm, "urlopen", side_effect=[TimeoutError(), Resposta()]) as abrir:
            osm.buscar_municipio(dormir=lambda _: None)
        self.assertEqual(abrir.call_count, 2)

    def test_falha_de_conexao_usa_alternativo(self):
        with patch.object(osm, "urlopen", side_effect=[URLError(ConnectionResetError()), Resposta()]) as abrir:
            osm.buscar_municipio(dormir=lambda _: None)
        self.assertEqual(abrir.call_count, 2)

    def test_retry_after_e_fonte_final(self):
        esperas = []
        with tempfile.TemporaryDirectory() as pasta, patch.object(osm, "urlopen", side_effect=[erro_http(503, "45"), Resposta()]):
            destino = Path(pasta) / "captura"
            resultado = capturar_fonte(destino, dormir=esperas.append)
            self.assertEqual(esperas, [45])
            self.assertEqual(resultado["sha256_fonte"], hashlib.sha256((destino / "fonte.json").read_bytes()).hexdigest())

    def test_retry_after_longo_interrompe(self):
        with patch.object(osm, "urlopen", side_effect=erro_http(503, "120")) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(max_espera=60, dormir=lambda _: self.fail("Espera indevida"))
        self.assertEqual(abrir.call_count, 1)

    def test_retry_after_em_data_interrompe(self):
        futuro = datetime.now(timezone.utc) + timedelta(seconds=120)
        with patch.object(osm, "urlopen", side_effect=erro_http(503, format_datetime(futuro, usegmt=True))) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(max_espera=60, dormir=lambda _: self.fail("Espera indevida"))
        self.assertEqual(abrir.call_count, 1)

    def test_limite_de_espera_nao_e_contornado(self):
        with patch.object(osm, "urlopen", side_effect=erro_http(502)) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(max_espera=0, dormir=lambda _: self.fail("Espera indevida"))
        self.assertEqual(abrir.call_count, 1)

    def test_fonte_antiga_nao_e_publicada_nem_repetida(self):
        self.conferir_data_recusada(datetime.now(timezone.utc) - timedelta(days=31))

    def test_fonte_futura_nao_e_publicada_nem_repetida(self):
        self.conferir_data_recusada(datetime.now(timezone.utc) + timedelta(minutes=10))

    def conferir_data_recusada(self, data):
        with tempfile.TemporaryDirectory() as pasta, patch.object(osm, "urlopen", return_value=Resposta(fonte(data))) as abrir:
            destino = Path(pasta) / "captura"
            with self.assertRaises(ErroCaptura):
                capturar_fonte(destino, dormir=lambda _: self.fail("Espera indevida"))
            self.assertFalse((destino / "fonte.json").exists())
            self.assertEqual(json.loads((destino / "relatorio.json").read_text())["status"], "falha")
        self.assertEqual(abrir.call_count, 1)

    def test_json_nao_finito_nao_e_repetido(self):
        dados = fonte()
        dados["extra"] = float("nan")
        with patch.object(osm, "urlopen", return_value=Resposta(dados)) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(dormir=lambda _: self.fail("Espera indevida"))
        self.assertEqual(abrir.call_count, 1)


class CliFonteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.pasta = Path(self.temp.name)
        self.saida = self.pasta / "captura"
        self.github = self.pasta / "github-output"
        env = patch.dict(os.environ, {"GITHUB_OUTPUT": str(self.github), "OSM_OVERPASS_URLS": ",".join(osm.MIRRORS_PADRAO)})
        env.start()
        self.addCleanup(env.stop)

    def executar(self):
        saida = io.StringIO()
        with redirect_stdout(saida):
            codigo = cli.main(["--saida", str(self.saida), "--tentativas", "1", "--max-espera", "0"])
        return codigo, json.loads(saida.getvalue())

    def test_cli_exporta_hash_dos_bytes_arquivados_sem_banco(self):
        with patch.object(osm, "urlopen", return_value=Resposta()), patch("services.database.get_db_connection", side_effect=AssertionError("Banco proibido")):
            codigo, resultado = self.executar()
        self.assertEqual(codigo, 0)
        sha = hashlib.sha256((self.saida / "fonte.json").read_bytes()).hexdigest()
        self.assertEqual(resultado["sha256_fonte"], sha)
        self.assertEqual(self.github.read_text(), "sha256_fonte=" + sha + "\n")
        self.assertEqual(json.loads((self.saida / "manifesto.json").read_text())["sha256"]["fonte.json"], sha)
        self.assertFalse(resultado["mysql_consultado"])
        self.assertFalse(resultado["gravacao_banco_habilitada"])

    def test_cli_falha_nao_exporta_hash_e_preserva_relatorio(self):
        with patch.object(osm, "urlopen", side_effect=TimeoutError()):
            codigo, resultado = self.executar()
        self.assertEqual(codigo, 2)
        self.assertEqual(resultado["status"], "falha")
        self.assertFalse(self.github.exists())
        self.assertFalse((self.saida / "fonte.json").exists())
        self.assertEqual(json.loads((self.saida / "relatorio.json").read_text())["status"], "falha")

    def test_cli_falha_nao_apaga_outputs_anteriores(self):
        self.github.write_text("saida_anterior=preservada\n")
        with patch.object(osm, "urlopen", side_effect=TimeoutError()):
            codigo, _ = self.executar()
        self.assertEqual(codigo, 2)
        self.assertEqual(self.github.read_text(), "saida_anterior=preservada\n")

    def test_cli_nao_sobrescreve_pasta_existente(self):
        self.saida.mkdir()
        antigo = self.saida / "fonte.json"
        antigo.write_bytes(b"fonte-anterior")
        with patch.object(osm, "urlopen") as abrir:
            codigo, _ = self.executar()
        self.assertEqual(codigo, 2)
        self.assertEqual(antigo.read_bytes(), b"fonte-anterior")
        self.assertFalse(self.github.exists())
        abrir.assert_not_called()

    def test_cli_sem_github_output_continua_funcionando(self):
        with patch.dict(os.environ, {"GITHUB_OUTPUT": ""}), patch.object(osm, "urlopen", return_value=Resposta()):
            self.assertEqual(self.executar()[0], 0)
        self.assertTrue((self.saida / "fonte.json").is_file())


if __name__ == "__main__":
    unittest.main()
