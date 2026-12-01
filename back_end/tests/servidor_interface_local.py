"""API descartável para inspeção visual local. Nenhuma conexão de banco/escrita.

python tests/servidor_interface_local.py
EXPO_PUBLIC_API_URL=http://127.0.0.1:18765 (somente no processo de desenvolvimento)
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

POSTOS: list[dict[str, Any]] = [{
    "id": 1, "nome": "Posto simulado — validação local", "endereco": "Endereço de demonstração",
    "bairro": "Centro", "latitude": -7.115, "longitude": -34.861,
    "marca": "Demonstração", "tipo_posto": "Convencional", "preco_gasolina": 6.01,
    "combustivel_referencia": "gasolina_comum", "preco_referencia": 6.01,
    "unidade_referencia": "L", "data_atualizacao": "2026-12-01T12:00:00Z",
    "combustiveis": [{"codigo": codigo, "nome": nome, "unidade": "L",
        "disponivel": True, "origem": "manual", "preco": preco,
        "atualizado_em": "2026-12-01T12:00:00Z", "autor_nome": "Demonstração"}
        for codigo, nome, preco in [("gasolina_comum", "Gasolina Comum", 6.01),
                                   ("etanol", "Etanol", 4.01)]],
}]
for codigo in ("gasolina_aditivada", "diesel", "gnv", "recarga_eletrica"):
    POSTOS[0]["combustiveis"].append({
        "codigo": codigo, "disponivel": None, "origem": None,
        "preco": None, "atualizado_em": None, "autor_nome": None,
    })


class Handler(BaseHTTPRequestHandler):
    def responder(self, status, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,Authorization")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        caminho = urlsplit(self.path).path
        self.responder(200, POSTOS) if caminho == "/postos" else self.responder(404, {"erro": "Rota não simulada"})

    def do_OPTIONS(self):
        self.responder(200, {})

    def do_POST(self):
        self.responder(405, {"erro": "Escritas desabilitadas na API simulada"})

    do_PATCH = do_POST
    do_PUT = do_POST
    do_DELETE = do_POST


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 18765), Handler).serve_forever()
