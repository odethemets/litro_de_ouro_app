"""Política temporal sem relógio/fuso da máquina, rede ou alteração de dados reais."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.datas import para_banco_utc, serializar_data, historico_publico


class DatasTests(unittest.TestCase):
    def test_driver_recebe_utc_ingenuo_convertido_antes_de_escapar(self):
        from pymysql.converters import escape_datetime
        origem = datetime(2026, 12, 1, 1, 30, tzinfo=timezone(timedelta(hours=2)))
        valor = para_banco_utc(origem)
        self.assertIsNone(valor.tzinfo)
        self.assertEqual(valor, datetime(2026, 11, 30, 23, 30))
        self.assertEqual(escape_datetime(valor, {}), "'2026-11-30 23:30:00'")
        with self.assertRaises(ValueError):
            para_banco_utc(datetime(2026, 12, 1))

    def test_naive_legado_nao_recebe_offset_inventado(self):
        self.assertEqual(serializar_data(datetime(2026, 12, 1, 1, 30)), "2026-12-01T01:30:00")

    def test_instante_comprovado_e_offset_explicito(self):
        self.assertEqual(serializar_data(datetime(2026, 12, 1, 1, 30), origem_utc=True), "2026-12-01T01:30:00Z")
        self.assertEqual(serializar_data(datetime(2026, 12, 1, 1, 30,
            tzinfo=timezone(timedelta(hours=2)))), "2026-11-30T23:30:00Z")

    def test_data_civil_nao_ganha_hora_ou_fuso(self):
        self.assertEqual(serializar_data(date(2026, 12, 1), origem_utc=True), "2026-12-01")

    def test_ausente_invalido(self):
        for valor in (None, "inválido", 0):
            self.assertIsNone(serializar_data(valor))

    def test_historico_converte_dia_so_com_evento_utc(self):
        row = dict(data_original=datetime(2026, 12, 1, 1, 30),
            publicado_em_utc=datetime(2026, 12, 1, 1, 30), data_formatada="01/12/2026 01:30")
        r = historico_publico(row)
        self.assertEqual(r["data_formatada"], "30/11/2026 22:30")
        self.assertEqual(r["data_instante"], "2026-12-01T01:30:00Z")
        r = historico_publico(dict(data_original=datetime(2026, 12, 1), data_formatada="01/12/2026"))
        self.assertIsNone(r["data_instante"])
        self.assertIn("fuso não informado", r["data_formatada"])

    def test_rotas_e_catalogo_usam_ancora_utc_sem_alterar_data_armazenada(self):
        from flask import Flask
        from app.rotas import postos
        from test_consulta_catalogo_sql import BancoConsulta
        from services.catalogo_postos import consultar_catalogo, validar_filtros
        banco = BancoConsulta()
        self.addCleanup(banco.conn.close)
        banco.posto(1)
        banco.preco(1, 1, 6.2, "2026-11-30 22:30:00")
        banco.conn.execute("INSERT INTO eventos_preco VALUES(1,'2026-12-01 01:30:00')")
        resultado = consultar_catalogo(banco, None, 25, 500, validar_filtros({}), lambda *_: 0)
        self.assertEqual(resultado[0]["combustiveis"][0]["atualizado_em"], "2026-12-01T01:30:00Z")
        app = Flask(__name__)
        app.register_blueprint(postos.postos_bp, url_prefix="/postos")
        with patch.object(postos, "get_db_connection", return_value=banco):
            r = app.test_client().get("/postos/1/historico").get_json()[0]
        self.assertEqual(r["data_instante"], "2026-12-01T01:30:00Z")
        self.assertEqual(r["data_formatada"], "30/11/2026 22:30")
        self.assertEqual(banco.conn.execute("SELECT data_registro FROM registos_preco").fetchone()[0], "2026-11-30 22:30:00")


if __name__ == "__main__":
    unittest.main()
