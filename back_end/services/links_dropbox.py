"""URLs públicas de imagens: preserva parâmetros de acesso dos links modernos."""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def url_imagem(url):
    partes=urlsplit(url)
    parametros=[(k,v) for k,v in parse_qsl(partes.query,keep_blank_values=True) if k not in {'dl','raw'}]
    parametros.append(('raw','1'))
    return urlunsplit((partes.scheme,partes.netloc,partes.path,urlencode(parametros),partes.fragment))
