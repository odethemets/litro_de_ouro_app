"""Entrada legada desativada: médias não devem virar preços observados."""
import json


def main(argv=None):
    print(json.dumps({
        "status": "legado_desativado",
        "gravacao_habilitada": False,
        "mensagem": 'Use importar_catalogo_eletropostos.py para prévia e cadastro por chave externa.',
    }, ensure_ascii=False))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
