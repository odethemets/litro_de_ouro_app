"""Captura real com HTTP simulado; não depende de Overpass ou banco."""
import hashlib
import io
import json
import os
from pathlib import Path
import ssl
import tempfile
from email.message import Message
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError, URLError
from urllib.request import Request

from services import osm_service as osm
from services.operacao_osm import capturar_fonte
from services import transporte_overpass as transporte
from test_captura_osm_local import fonte


class Resposta:
    def __init__(self, corpo=None, bruto=None, status=200):
        self.bruto = json.dumps(corpo if corpo is not None else fonte()).encode() if bruto is None else bruto
        self.status = status
    def __enter__(self): return self
    def __exit__(self, *_): return False
    def getcode(self): return self.status
    def read(self, limite): return self.bruto[:limite]


def erro_http(status, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError(osm.MIRRORS_PADRAO[0], status, "erro simulado", headers, io.BytesIO())


class CapturaRobustaTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"OSM_OVERPASS_URLS": ",".join(osm.MIRRORS_PADRAO)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_sucesso_arquiva_hash_e_nao_consulta_banco(self):
        with tempfile.TemporaryDirectory() as pasta, patch.object(osm, "urlopen", return_value=Resposta()), patch(
            "services.database.get_db_connection", side_effect=AssertionError("Banco proibido")):
            destino = Path(pasta) / "nova"
            r = capturar_fonte(destino)
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["sha256_fonte"], hashlib.sha256((destino / "fonte.json").read_bytes()).hexdigest())
            self.assertFalse(r["mysql_consultado"])

    def test_timeout_esgota_tres_tentativas_com_espera_limitada(self):
        esperas = []
        with patch.object(osm, "urlopen", side_effect=TimeoutError()) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(tentativas=3, max_espera=90, dormir=esperas.append)
        self.assertEqual(abrir.call_count, 3)
        self.assertEqual(esperas, [30, 60])

    def test_429_respeita_retry_after_e_troca_endpoint_aprovado(self):
        esperas = []
        erro = erro_http(429, "45")
        with patch.object(osm, "urlopen", side_effect=[erro, Resposta()]) as abrir:
            _, meta = osm.buscar_municipio(max_espera=60, dormir=esperas.append)
        self.assertEqual(meta["tentativas"], 2)
        self.assertEqual(esperas, [45])
        self.assertNotEqual(abrir.call_args_list[0].args[0].full_url, abrir.call_args_list[1].args[0].full_url)

    def test_503_ou_falha_conexao_podem_ser_seguidos_de_sucesso(self):
        for erro in (erro_http(503), URLError(ConnectionResetError())):
            with self.subTest(tipo=type(erro).__name__), patch.object(osm, "urlopen", side_effect=[erro, Resposta()]):
                self.assertEqual(osm.buscar_municipio(dormir=lambda _: None)[1]["tentativas"], 2)

    def test_400_403_406_nao_sao_repetidos(self):
        for status in (400, 403, 406):
            erro = erro_http(status)
            with self.subTest(status=status), patch.object(osm, "urlopen", side_effect=erro) as abrir:
                with self.assertRaises(osm.OSMIndisponivel):
                    osm.buscar_municipio(dormir=lambda _: self.fail("Espera indevida"))
                self.assertEqual(abrir.call_count, 1)

    def test_json_invalido_estrutura_remark_e_nao_finito_nao_sao_repetidos(self):
        for bruto in (b"<html>erro</html>", b"[]", b'{"elements":[],"remark":"timeout"}', b'{"elements":[],"x":NaN}'):
            with self.subTest(bruto=bruto), patch.object(osm, "urlopen", return_value=Resposta(bruto=bruto)) as abrir:
                with self.assertRaises(osm.OSMIndisponivel):
                    osm.buscar_municipio(dormir=lambda _: self.fail("Espera indevida"))
                self.assertEqual(abrir.call_count, 1)

    def test_retry_after_excessivo_nao_e_antecipado(self):
        self.assertLessEqual(osm.interpretar_retry_after("999999999999"), 301)
        erro = erro_http(429, "999999999999")
        with patch.object(osm, "urlopen", side_effect=erro) as abrir:
            with self.assertRaises(osm.OSMIndisponivel):
                osm.buscar_municipio(max_espera=300, dormir=lambda _: self.fail("Espera indevida"))
            self.assertEqual(abrir.call_count, 1)

    def test_falha_preserva_fonte_anterior_e_nao_publica_fonte_vazia(self):
        with tempfile.TemporaryDirectory() as pasta:
            antiga = Path(pasta) / "fonte-anterior.json"
            antiga.write_bytes(b"fonte-validada-preservada")
            with patch.object(osm, "urlopen", side_effect=TimeoutError()):
                with self.assertRaises(osm.OSMIndisponivel):
                    capturar_fonte(Path(pasta) / "nova", tentativas=1)
            self.assertEqual(antiga.read_bytes(), b"fonte-validada-preservada")
            self.assertFalse((Path(pasta) / "nova/fonte.json").exists())
            self.assertEqual(json.loads((Path(pasta) / "nova/relatorio.json").read_text())["status"], "falha")

    def test_pasta_existente_nao_e_sobrescrita(self):
        with tempfile.TemporaryDirectory() as pasta, patch.object(osm, "urlopen") as abrir:
            with self.assertRaises(FileExistsError): capturar_fonte(pasta)
            abrir.assert_not_called()

    def test_timeout_conexao_e_leitura_separados_com_tls(self):
        contexto = ssl.create_default_context()
        conn = transporte.ConexaoOverpass("overpass-api.de", leitura=45, context=contexto)
        self.assertEqual(conn.timeout, 10)
        conn.sock = Mock()
        with patch("http.client.HTTPSConnection.connect"):
            conn.connect()
        conn.sock.settimeout.assert_called_once_with(45)
        self.assertTrue(contexto.check_hostname)
        self.assertEqual(contexto.verify_mode, ssl.CERT_REQUIRED)

    def test_url_arbitraria_e_redirect_nao_sao_aceitos(self):
        with self.assertRaises(ValueError):
            transporte.abrir_overpass(Request("https://exemplo.invalid/api/interpreter"), timeout=45)
        from http.client import HTTPMessage
        with self.assertRaises(HTTPError) as contexto:
            transporte.SemRedirecionamento().redirect_request(Request(osm.MIRRORS_PADRAO[0]),
                io.BytesIO(), 302, "redirect", HTTPMessage(), "https://exemplo.invalid/")
        contexto.exception.close()


if __name__ == "__main__": unittest.main()
