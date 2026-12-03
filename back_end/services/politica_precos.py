"""Permissão de cadastro calculada pela conta autenticada, nunca pelo cliente."""
import os
from typing import TypedDict, NotRequired

from services.servicos_postos import administradores


class PoliticaPrecos(TypedDict):
    administrativo: bool
    exige_gps: bool
    karma_por_preco: int
    idempotencia_disponivel: NotRequired[bool]


def politica_precos(usuario_id: int) -> PoliticaPrecos:
    administrativo = usuario_id in administradores()
    politica: PoliticaPrecos = {
        "administrativo": administrativo,
        "exige_gps": not administrativo,
        "karma_por_preco": 0 if administrativo else 5,
    }
    if os.getenv("IDEMPOTENCIA_PRECOS_ATIVA", "").lower() == "true":
        politica["idempotencia_disponivel"] = True
    return politica
