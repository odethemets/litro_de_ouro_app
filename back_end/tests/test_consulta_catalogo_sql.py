"""Executa as consultas reais sobre SQLite descartável, sem rede ou TiDB."""
from datetime import datetime
import math
from pathlib import Path
import sys
import unittest
import unicodedata
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_medias_iniciais import Banco as BancoMedias
from services.catalogo_postos import consultar_catalogo, validar_filtros
from app.utils.geofence import haversine_m


class BancoConsulta(BancoMedias):
    def __init__(self):
        super().__init__()
        self.open = True
        for nome, aridade, funcao in (
            ("RADIANS", 1, math.radians), ("SIN", 1, math.sin),
            ("COS", 1, math.cos), ("ASIN", 1, math.asin),
            ("SQRT", 1, math.sqrt), ("POWER", 2, pow),
            ("LEAST", 2, min), ("GREATEST", 2, max),
            ("LOWER", 1, lambda s: s.lower() if s is not None else None),
            ("DATE_FORMAT", 2, lambda valor, formato: datetime.fromisoformat(valor).strftime(
                formato.replace("%%", "%").replace("%i", "%M"))),
        ):
            self.conn.create_function(nome, aridade, funcao)
        self.conn.create_collation("utf8mb4_bin", lambda a, b: (a > b) - (a < b))
        def sem_acentos(valor):
            return "".join(c for c in unicodedata.normalize("NFKD", valor.casefold())
                           if not unicodedata.combining(c))
        self.conn.create_collation("utf8mb4_unicode_ci", lambda a, b:
            (sem_acentos(a) > sem_acentos(b)) - (sem_acentos(a) < sem_acentos(b)))
        self.conn.execute("DELETE FROM postos")

    def close(self):
        # O cliente Flask fecha sua conexão; a fixture mantém o SQLite até cleanup.
        self.open = False

    def posto(self, ident, *, marca="Shell", lat=-7.11, lon=-34.86, tipo="Convencional"):
        self.conn.execute("""INSERT INTO postos
            (id,nome,tipo_posto,cidade,uf,latitude,longitude,marca)
            VALUES(?,?,?,'João Pessoa','PB',?,?,?)""",
            (ident, f"Posto {ident}", tipo, lat, lon, marca))

    def oferta(self, posto, codigo="gasolina_comum", manual=1, osm=None):
        self.conn.execute("INSERT INTO postos_combustiveis VALUES(?,?,?,?)",
                          (posto, codigo, manual, osm))

    def preco(self, ident, posto, valor, data="2026-11-30 10:00:00", produto="Gasolina Comum"):
        self.conn.execute("INSERT INTO registos_preco VALUES(?,?,NULL,?,?,?)",
                          (ident, posto, produto, valor, data))


class ConsultaSQLTests(unittest.TestCase):
    def setUp(self):
        self.db = BancoConsulta()
        self.addCleanup(self.db.conn.close)

    def consulta(self, args=None, *, centro=None, raio=25, limite=500):
        return consultar_catalogo(self.db, centro, raio, limite,
                                   validar_filtros(args or {}), haversine_m)

    def test_marca_e_oferta_antes_do_limite_com_mais_de_500_ids(self):
        for ident in range(1, 503):
            self.db.posto(ident, marca="Shell" if ident <= 500 else "BR")
        self.db.oferta(501, manual=0, osm=1)
        self.db.oferta(502)
        resultado = self.consulta({"marca": "Petrobras", "combustiveis": "gasolina_comum"}, limite=1)
        self.assertEqual([p["id"] for p in resultado], [502])

    def test_ordenacao_por_preco_antes_do_limite(self):
        for ident in range(1, 503):
            self.db.posto(ident)
            self.db.oferta(ident)
            self.db.preco(ident, ident, 7 if ident < 501 else 5)
        resultado = self.consulta({"ordenar": "preco"}, limite=2)
        self.assertEqual([p["id"] for p in resultado], [501, 502])
        self.assertTrue(all(p["preco_referencia"] == 5 for p in resultado))

    def test_distancia_exata_antes_do_limite(self):
        self.db.posto(1, lat=-7.1, lon=-34.85)  # Dentro da caixa, fora do círculo de 1 km.
        self.db.posto(2, lat=-7.109, lon=-34.86)
        self.db.posto(3, lat=-7.108, lon=-34.86)
        resultado = self.consulta(centro=(-7.11, -34.86), raio=1, limite=1)
        self.assertEqual([p["id"] for p in resultado], [2])
        self.assertAlmostEqual(resultado[0]["distancia_m"], 111, delta=1)

    def test_ordenacao_distancia_nao_e_perdida_por_arredondamento(self):
        self.db.posto(1, lat=-7.110002)
        self.db.posto(2, lat=-7.110001)
        self.assertEqual([p["id"] for p in self.consulta(centro=(-7.11, -34.86))], [2, 1])

    def test_antimeridiano_nao_perde_posto_no_raio(self):
        self.db.posto(1, lat=10, lon=-179.999)
        self.assertEqual([p["id"] for p in self.consulta(centro=(10, 179.999), raio=1)], [1])

    def test_sem_localizacao_preserva_nulos_e_ordem_por_id(self):
        self.db.posto(2)
        self.db.posto(1)
        resultado = self.consulta(limite=1)
        self.assertEqual(resultado[0]["id"], 1)
        self.assertNotIn("distancia_m", resultado[0])
        self.assertIsNone(resultado[0]["preco_referencia"])
        self.assertIsNone(resultado[0]["combustiveis"][0]["disponivel"])

    def test_maior_id_com_data_antiga_nao_vence(self):
        self.db.posto(1)
        self.db.preco(1, 1, 5.5, "2026-11-30 10:00:00")
        self.db.preco(99, 1, 9, "2026-11-29 10:00:00")
        self.assertEqual(self.consulta()[0]["preco_referencia"], 5.5)

    def test_mesma_data_desempata_por_id(self):
        self.db.posto(1)
        self.db.preco(1, 1, 5.5)
        self.db.preco(2, 1, 5.7)
        oferta = self.consulta()[0]["combustiveis"][0]
        self.assertEqual((oferta["registo_id"], oferta["preco"]), (2, 5.7))

    def test_sem_preco_vai_apos_precos_observados(self):
        self.db.posto(1)
        self.db.posto(2)
        self.db.preco(1, 2, 5.5)
        self.assertEqual([p["id"] for p in self.consulta({"ordenar": "preco"}, limite=1)], [2])

    def test_opt_in_de_media_preserva_proveniencia_e_prioridade_do_observado(self):
        from services import referencias_medias as medias
        self.db.posto(1)
        self.db.posto(2)
        self.db.preco(1, 2, 6.8)
        self.db.conn.execute("""INSERT INTO referencias_medias_iniciais
            (posto_id,combustivel_codigo,preco,municipio_referencia,uf_referencia,
             periodo_inicio,periodo_fim,amostra,fonte_sha256,snapshot_sha256)
            VALUES(1,'gasolina_comum',6.20,'JOAO PESSOA','PB',?,?,?,?,?)""",
            (medias.INICIO.isoformat(), medias.FIM.isoformat(), 19, medias.FONTE_SHA256, "a" * 64))
        self.assertIsNone(self.consulta()[0]["preco_referencia"])
        resultado = consultar_catalogo(self.db, None, 25, 2,
            validar_filtros({"ordenar": "preco"}), haversine_m, incluir_estimativas=True)
        self.assertEqual([p["id"] for p in resultado], [2, 1])
        oferta = resultado[1]["combustiveis"][0]
        self.assertIn("estimativa", oferta)
        self.assertIsNone(oferta["registo_id"])
        self.assertIsNone(oferta["autor_nome"])

    def test_alias_de_recarga_e_unidade_sem_emprestar_gasolina(self):
        self.db.posto(1, tipo="Eletroposto")
        self.db.oferta(1, "recarga_eletrica")
        self.db.preco(1, 1, 2.2, produto="Recarga Elétrica")
        self.db.preco(2, 1, 2.3, produto="Recarga Elétrica (kWh)")
        self.db.preco(3, 1, 9)
        posto = self.consulta({"combustiveis": "recarga_eletrica"})[0]
        self.assertEqual((posto["preco_referencia"], posto["unidade_referencia"]), (2.3, "kWh"))

    def test_filtro_de_marca_e_parametrizado(self):
        self.db.posto(1)
        self.assertEqual(self.consulta({"marca": "Shell' OR 1=1 --"}), [])

    def test_marca_preserva_normalizacao_de_alias_com_acento(self):
        self.db.posto(1, marca=" ÁLÉ ")
        resultado = self.consulta({"marca": "Ale"})
        self.assertEqual([p["id"] for p in resultado], [1])
        self.assertEqual(resultado[0]["marca"], "Ale")

    def test_rota_atual_e_catalogo_concordam_e_historico_e_estavel(self):
        from flask import Flask
        from app.rotas import postos
        self.db.posto(1)
        self.db.preco(1, 1, 5.5, "2026-11-30 10:00:00")
        self.db.preco(2, 1, 5.7, "2026-11-30 10:00:00")
        self.db.preco(99, 1, 9, "2026-11-29 10:00:00")
        app = Flask(__name__)
        app.register_blueprint(postos.postos_bp, url_prefix="/postos")
        with patch.object(postos, "get_db_connection", return_value=self.db):
            client = app.test_client()
            atual = client.get("/postos/1/precos")
            historico = client.get("/postos/1/historico")
        self.assertEqual(atual.status_code, 200)
        self.assertEqual(historico.status_code, 200)
        dados_atuais = atual.get_json()
        dados_historico = historico.get_json()
        self.assertEqual(dados_atuais[0]["preco"], self.consulta()[0]["preco_referencia"])
        self.assertEqual([p["registo_id"] for p in dados_historico], [2, 1, 99])

    def test_historico_recarga_inclui_os_dois_nomes_legados(self):
        from flask import Flask
        from app.rotas import postos
        self.db.posto(1, tipo="Eletroposto")
        self.db.preco(1, 1, 2.2, produto="Recarga Elétrica")
        self.db.preco(2, 1, 2.3, produto="Recarga Elétrica (kWh)")
        app = Flask(__name__)
        app.register_blueprint(postos.postos_bp, url_prefix="/postos")
        with patch.object(postos, "get_db_connection", return_value=self.db):
            resposta = app.test_client().get("/postos/1/historico", query_string={
                "tipo_combustivel": "Recarga Elétrica",
            })
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual([p["registo_id"] for p in resposta.get_json()], [2, 1])

    def test_historico_da_conta_desempata_por_id(self):
        from flask import Flask
        from app.rotas import atividade
        self.db.posto(1)
        self.db.preco(1, 1, 5.5)
        self.db.preco(2, 1, 5.7)
        self.db.conn.execute("UPDATE registos_preco SET usuario_id=7")
        with Flask(__name__).test_request_context(), patch.object(atividade, "get_db_connection", return_value=self.db):
            resposta, status = atividade.meus_registos.__wrapped__(7)
        self.assertEqual(status, 200)
        self.assertEqual([p["id"] for p in resposta.get_json()], [2, 1])


if __name__ == "__main__":
    unittest.main()
