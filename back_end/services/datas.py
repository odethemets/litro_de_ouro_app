"""Fronteiras temporais: DATETIME do driver é ingênuo; UTC exige proveniência."""
from datetime import date, datetime, timedelta, timezone
from typing import Any

FORTALEZA = timezone(timedelta(hours=-3))


def para_banco_utc(valor: datetime) -> datetime:
    if valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError("instante_sem_offset")
    return valor.astimezone(timezone.utc).replace(tzinfo=None)


def serializar_data(valor, *, origem_utc=False):
    if isinstance(valor, datetime):
        if valor.tzinfo is not None:
            return valor.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        if origem_utc:
            return valor.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        return valor.isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    return None


def historico_publico(registro, *, somente_dia=False) -> dict[str, Any]:
    """Evento UTC é a âncora de publicação; o relógio legado não é convertido."""
    original = registro.pop("data_original", None)
    evento = registro.pop("publicado_em_utc", None)
    registro["data_instante"] = serializar_data(evento, origem_utc=True)
    registro["data_original"] = serializar_data(original)
    if isinstance(evento, datetime):
        instante = evento.replace(tzinfo=timezone.utc) if evento.tzinfo is None else evento
        formato = "%d/%m/%Y" if somente_dia else "%d/%m/%Y %H:%M"
        registro["data_formatada"] = instante.astimezone(FORTALEZA).strftime(formato)
    else:
        registro["data_formatada"] += " (fuso não informado)"
    return registro
