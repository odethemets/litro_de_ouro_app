"""Validação municipal compartilhada; sem banco, rede ou configuração privada."""
from datetime import datetime, timezone
import hashlib
import json
import math
from typing import Any, TypeGuard

MAX_BYTES = 16 * 1024 * 1024

class ErroCaptura(ValueError):
    """Códigos controlados, sem dados privados do processo."""


def rejeitar_constante(valor):
    raise ErroCaptura("json_nao_finito")


def numero(valor: Any) -> TypeGuard[int | float]:
    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


def validar_fonte(
    bruto: bytes,
    agora=None,
) -> dict[str, Any]:
    if not bruto or len(bruto) > MAX_BYTES:
        raise ErroCaptura("fonte_vazia_ou_acima_do_limite")

    try:
        corpo = json.loads(
            bruto,
            parse_constant=rejeitar_constante,
        )
    except (ValueError, UnicodeError):
        raise ErroCaptura(
            "json_invalido_ou_nao_finito"
        ) from None

    if not isinstance(corpo, dict) or corpo.get("remark"):
        raise ErroCaptura("resposta_incompleta")

    elementos = corpo.get("elements")

    if (
        not isinstance(elementos, list)
        or not 2 <= len(elementos) <= 5000
        or not all(
            isinstance(item, dict)
            for item in elementos
        )
    ):
        raise ErroCaptura("elementos_invalidos")

    areas = [
        item
        for item in elementos
        if item.get("type") == "area"
    ]

    if len(areas) != 1:
        raise ErroCaptura("area_ausente_ou_ambigua")

    tags = areas[0].get("tags")

    if (
        not isinstance(tags, dict)
        or tags.get("boundary") != "administrative"
        or tags.get("admin_level") != "8"
        or tags.get("IBGE:GEOCODIGO") != "2507507"
    ):
        raise ErroCaptura("municipio_divergente")

    vistos = set()

    locais = [
        item
        for item in elementos
        if item.get("type") != "area"
    ]

    for item in locais:
        tipo = item.get("type")
        identificador = item.get("id")
        centro = (
            item
            if tipo == "node"
            else item.get("center")
        )
        tags = item.get("tags")

        if (
            tipo not in ("node", "way", "relation")
            or type(identificador) is not int
            or identificador <= 0
            or not isinstance(tags, dict)
            or tags.get("amenity")
            not in ("fuel", "charging_station")
            or not isinstance(centro, dict)
        ):
            raise ErroCaptura("local_invalido")

        lat = centro.get("lat")
        lon = centro.get("lon")

        if (
            not numero(lat)
            or not numero(lon)
            or not -7.25 <= lat <= -6.95
            or not -35.0 <= lon <= -34.7
        ):
            raise ErroCaptura(
                "coordenadas_fora_do_recorte"
            )

        chave = (tipo, identificador)

        if chave in vistos:
            raise ErroCaptura("elemento_duplicado")

        vistos.add(chave)

    meta = corpo.get("osm3s")
    valor = (
        meta.get("timestamp_osm_base")
        if isinstance(meta, dict)
        else None
    )

    if not isinstance(valor, str):
        raise ErroCaptura("data_ausente")

    try:
        data = datetime.fromisoformat(
            valor.replace("Z", "+00:00")
        )
    except ValueError:
        raise ErroCaptura("data_invalida") from None

    if data.tzinfo is None:
        raise ErroCaptura("data_sem_fuso")

    agora = (
        datetime.now(timezone.utc)
        if agora is None
        else agora
    )

    idade = (agora - data).total_seconds()

    if not -300 <= idade <= 30 * 86400:
        raise ErroCaptura("fonte_futura_ou_antiga")

    return {
        "consulta_municipal_validada": True,
        "municipio_ibge": "2507507",
        "elementos_locais": len(locais),
        "data_base_fonte_utc": data.astimezone(
            timezone.utc
        ).isoformat(),
        "sha256_fonte": hashlib.sha256(
            bruto
        ).hexdigest(),
    }


