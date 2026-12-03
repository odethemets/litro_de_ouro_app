"""Recibo persistido na mesma transação dos preços, Karma e fila."""
import hashlib
import json
import re


class ConflitoIdempotencia(ValueError):
    pass


def validar_chave(valor):
    if not isinstance(valor, str) or not re.fullmatch(r"[0-9a-f]{32}", valor):
        raise ConflitoIdempotencia("Chave de envio inválida. Use 32 caracteres hexadecimais minúsculos.")
    return valor


def assinatura(posto_id, itens):
    # GPS não faz parte da identidade do negócio: uma consulta/repetição não
    # muda o local já verificado nem exige manter coordenadas no recibo.
    dados = {"posto_id": posto_id, "itens": [
        {"tipo": item["tipo"], "preco": format(item["preco"], ".2f"), "foto": item["foto"]}
        for item in itens
    ]}
    return hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def consultar(cursor, usuario_id, chave, esperado=None):
    cursor.execute("""
        SELECT assinatura,resposta FROM pedidos_preco
        WHERE usuario_id=%s AND chave=%s FOR UPDATE
    """, (usuario_id, chave))
    item = cursor.fetchone()
    if not item:
        return None
    if esperado is not None and item["assinatura"] != esperado:
        raise ConflitoIdempotencia("Esta chave já foi usada para outro conteúdo. Confira o envio anterior.")
    return json.loads(item["resposta"]) if isinstance(item["resposta"], (str, bytes)) else item["resposta"]


def guardar(cursor, usuario_id, chave, hash_pedido, resultado):
    cursor.execute("""
        INSERT INTO pedidos_preco(usuario_id,chave,assinatura,resposta,criado_em)
        VALUES(%s,%s,%s,%s,UTC_TIMESTAMP())
    """, (usuario_id, chave, hash_pedido, json.dumps(resultado, ensure_ascii=False)))
