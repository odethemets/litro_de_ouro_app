"""Restaura dois simuladores conhecidos sem alterar casos de teste ou produção."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]

CORRECOES = {
    "test_precos_lote.py": (
        "    def __enter__(self):\n     self.falha: str | None = None    \n",
        "    def __enter__(self):\n        return self\n",
    ),
    "test_catalogo_postos.py": (
        "\ndef close(self):\n        self.open = False",
        "\n    def fetchall(self):\n        return copy.deepcopy(self.resultado)\n"
        "    def close(self):\n        self.open = False",
    ),
}


def casos(fonte):
    return [
        ast.dump(no)
        for no in ast.walk(ast.parse(fonte.lstrip("\ufeff")))
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))
        and no.name.startswith("test_")
    ]


def planejar(root):
    plano = []
    for nome, (antigo, corrigido) in CORRECOES.items():
        arquivo = root / "tests" / nome
        original = arquivo.read_bytes()
        texto = original.decode("utf-8").replace("\r\n", "\n")
        if texto.count(antigo) == 1:
            novo = texto.replace(antigo, corrigido, 1)
        elif antigo not in texto and texto.count(corrigido) == 1:
            continue
        else:
            raise ValueError(
                f"{nome}: estrutura diferente da revisada; nenhum arquivo foi alterado."
            )
        if casos(texto) != casos(novo):
            raise ValueError("Um caso de teste mudou; operação recusada.")
        if b"\r\n" in original:
            novo = novo.replace("\n", "\r\n")
        plano.append((arquivo, original, novo.encode("utf-8")))
    return plano


def corrigir(root):
    plano = planejar(root)
    if not plano:
        print("Os dois simuladores já estão corrigidos.")
        return
    instante = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    pasta = root / "relatorios" / ("backup_simuladores_" + instante)
    pasta.mkdir(parents=True, exist_ok=False)
    for arquivo, original, _ in plano:
        if arquivo.read_bytes() != original:
            raise ValueError("Um arquivo mudou durante a conferência; operação recusada.")
        shutil.copy2(arquivo, pasta / arquivo.name)
    for arquivo, _, novo in plano:
        arquivo.write_bytes(novo)
        print("Corrigido:", arquivo.name)
    print("Backup:", pasta)


if __name__ == "__main__":
    try:
        corrigir(ROOT)
    except (OSError, UnicodeError, SyntaxError, ValueError) as erro:
        raise SystemExit(str(erro)) from None