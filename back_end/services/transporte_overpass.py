"""HTTP padrão com timeouts separados, proxy herdado e verificação TLS."""
from http.client import HTTPSConnection
import ssl
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, HTTPRedirectHandler, build_opener

from services.fontes_overpass import PERMITIDOS

TIMEOUT_CONEXAO = 10


class ConexaoOverpass(HTTPSConnection):
    def __init__(self, host, *, leitura, **kwargs):
        kwargs["timeout"] = TIMEOUT_CONEXAO
        super().__init__(host, **kwargs)
        self.leitura = leitura

    def connect(self):
        super().connect()
        if self.sock is not None:
            self.sock.settimeout(self.leitura)


class HTTPSOverpass(HTTPSHandler):
    def __init__(self, leitura):
        self.contexto = ssl.create_default_context()
        super().__init__(context=self.contexto)
        self.leitura = leitura

    def https_open(self, req):
        return self.do_open(
            lambda host, **kwargs: ConexaoOverpass(host, leitura=self.leitura, **kwargs),
            req, context=self.contexto,
        )


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirecionamento Overpass recusado", headers, fp)


def abrir_overpass(requisicao, *, timeout):
    if requisicao.full_url not in PERMITIDOS:
        raise ValueError("servidor_overpass_nao_permitido")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 120:
        raise ValueError("timeout_leitura_overpass_invalido")
    return build_opener(HTTPSOverpass(timeout), SemRedirecionamento()).open(
        requisicao, timeout=TIMEOUT_CONEXAO,
    )
