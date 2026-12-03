"""Cursor por ID, sem offset e com limite estrito de materialização."""
import re


def parametros(args):
    def numero(nome, padrao, maximo):
        bruto = args.get(nome)
        if bruto is None:
            return padrao
        if len(args.getlist(nome)) != 1 or not re.fullmatch(r"[1-9][0-9]{0,18}", bruto):
            raise ValueError("Cursor ou limite inválido.")
        valor = int(bruto)
        if valor > maximo:
            raise ValueError("Cursor ou limite acima do permitido.")
        return valor
    return numero("antes", None, 9223372036854775807), numero("limite", 50, 100)


def pagina(itens, limite):
    tem_mais = len(itens) > limite
    itens = itens[:limite]
    return itens, str(itens[-1]["id"]) if tem_mais else None
