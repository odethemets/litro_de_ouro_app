"""Executa o CLI existente por rodada, sem worker permanente no Render."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main(env=None, executar=None):
    env = dict(os.environ if env is None else env)
    executar = subprocess.run if executar is None else executar

    banco = env.get("ALERTAS_BANCO_ESPERADO", "").strip()
    processar = env.get("ALERTAS_PROCESSAR", "false").lower()

    ausentes = []

    if not env.get("DATABASE_URL", "").strip():
        ausentes.append("ALERTAS_DATABASE_URL")

    if not banco:
        ausentes.append("AL fetaERTAS_BANCO_ESPERADO")

    if ausentes:
        print(json.dumps({
            "status": "configuracao_incompleta",
            "ausentes": ausentes,
        }))
        return 2

    if processar not in {"true", "false"}:
        print(json.dumps({"status": "modo_invalido"}))
        return 2

    raiz = Path(__file__).resolve().parents[1]

    comando = [
        sys.executable,
        "-B",
        str(raiz / "scripts/executar_alertas.py"),
        "--banco",
        banco,
        "--limite",
        "100",
    ]

    if processar == "true":
        comando.append("--uma-rodada")

    try:
        with TemporaryDirectory(prefix="ldo-alertas-") as pasta:
            ca = env.pop("ALERTAS_DB_CA_PEM", "")

            if ca.strip():
                arquivo = Path(pasta) / "ca.pem"
                arquivo.write_text(ca, encoding="utf-8")
                arquivo.chmod(0o600)
                env["DB_SSL_CA"] = str(arquivo)

            return executar(
                comando,
                cwd=raiz,
                env=env,
                check=False,
            ).returncode

    except OSError:
        print(json.dumps({"status": "falha_ao_executar"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())