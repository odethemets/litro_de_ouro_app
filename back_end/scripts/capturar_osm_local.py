"""Captura municipal OSM por HTTP/1.1; não importa app, .env ou banco."""
import argparse
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import subprocess
import time
from typing import Any, TypeGuard

# Endpoint global atual da VK Maps, documentado na wiki oficial do Overpass.
URL_VK = "https://maps.vk.com/osm/tools/overpass/api/interpreter"
URL = URL_VK
MAX_BYTES = 16 * 1024 * 1024

CONSULTA = (
    # ID da área já conhecida; tags continuam obrigatórias para confirmar o município.
    # O bbox limita o trabalho ao mesmo recorte aceito pelo validador, sem substituir a área.
    '[out:json][timeout:60];'
    'area(3600301405)["boundary"="administrative"]["admin_level"="8"]'
    '["IBGE:GEOCODIGO"="2507507"]->.municipio;'
    '.municipio out tags;('
    'nwr["amenity"="fuel"](-7.25,-35.0,-6.95,-34.7)(area.municipio);'
    'nwr["amenity"="charging_station"](-7.25,-35.0,-6.95,-34.7)(area.municipio);'
    ');out center tags;'
)


import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from services.validacao_fonte_osm import ErroCaptura, rejeitar_constante, numero, validar_fonte
from services.fontes_overpass import ALTERNATIVO, REGIONAL, PERMITIDOS


def consultar(comando, executar, servidores, dormir):
    """Alterna no máximo três servidores apenas em falhas transitórias de transporte."""
    tentativas = []
    for indice, servidor in enumerate(servidores):
        # Nunca reaproveita o corpo de uma tentativa anterior.
        Path(comando[comando.index("--output") + 1]).unlink(missing_ok=True)
        headers = Path(comando[comando.index("--dump-header") + 1])
        headers.unlink(missing_ok=True)
        resposta = executar(
            [*comando[:-1], servidor], capture_output=True, text=True,
            timeout=150, check=False,
        )
        info = json.loads(resposta.stdout or "{}", parse_constant=rejeitar_constante)
        if not isinstance(info, dict):
            raise ErroCaptura("metricas_invalidas")
        http = info.get("response_code", info.get("http_code"))
        retry_after = headers.exists() and any(
            linha.lower().startswith("retry-after:")
            for linha in headers.read_text(encoding="utf-8", errors="replace").splitlines()
        )
        tentativas.append({
            "servidor": servidor, "codigo_curl": resposta.returncode,
            "status_http": http if type(http) is int else None,
            "duracao_s": info.get("time_total") if numero(info.get("time_total")) else None,
            "retry_after_presente": retry_after,
        })
        transitorio = resposta.returncode in (5, 6, 7, 18, 28, 52, 55, 56, 92) or (
            resposta.returncode == 0 and http in (408, 500, 502, 503, 504)
        )
        # 429/Retry-After não são antecipados; TLS/403/406 e JSON inválido param.
        if not transitorio or retry_after or indice == len(servidores) - 1:
            return resposta, info, tentativas
        dormir(10)
    raise ErroCaptura("servidores_ausentes")


def main(argv=None, executar=None, dormir=time.sleep):
    parser = argparse.ArgumentParser(
        description=__doc__
    )
    parser.add_argument(
        "--saida",
        required=True,
        help="Pasta nova, ainda inexistente.",
    )
    parser.add_argument(
        "--ipv6",
        action="store_true",
    )
    parser.add_argument(
        "--servidor",
        choices=PERMITIDOS,
        default=URL,
        help="Endpoint HTTPS já permitido no projeto; mantém TLS e os limites da captura.",
    )
    parser.add_argument(
        "--contingencia", action="store_true",
        help="Em falha transitória, tenta a regional sul-americana e private.coffee, sem repetir recusas.",
    )

    args = parser.parse_args(argv)
    executar = (
        subprocess.run
        if executar is None
        else executar
    )
    pasta = Path(args.saida)

    try:
        pasta.mkdir(
            parents=True,
            exist_ok=False,
        )
    except OSError:
        print(json.dumps({
            "status": "falha",
            "erro": "pasta_indisponivel_ou_existente",
        }))
        return 2

    temporario = pasta / "resposta.tmp"

    relatorio: dict[str, Any] = {
        "status": "falha",
        "etapa": "consultar_overpass",
        "servidor": args.servidor,
        "protocolo_solicitado": "HTTP/1.1",
        "ipv6_solicitado": args.ipv6,
        "consulta_sha256": hashlib.sha256(CONSULTA.encode("utf-8")).hexdigest(),
        "osm_area_id_consultada": 3600301405,
        "consulta_municipal_validada": False,
        "mysql_consultado": False,
        "gravacao_banco_habilitada": False,
        "atribuicao": (
            "© OpenStreetMap contributors — ODbL"
        ),
        "licenca_url": (
            "https://www.openstreetmap.org/copyright"
        ),
    }

    codigo = 1

    try:
        comando = [
            "curl",
            "--silent",
            "--show-error",
            "--http1.1",
            "--proto",
            "=https",
            "--connect-timeout",
            "15",
            "--max-time",
            "120",
            "--max-filesize",
            str(MAX_BYTES),
            "--retry",
            "0",
            "--header",
            "Accept: application/json",
            "--user-agent",
            (
                "LitroDeOuro/diagnostico "
                "(+https://github.com/odethemets/litro_de_ouro_app)"
            ),
            "--request",
            "POST",
            "--data-urlencode",
            "data=" + CONSULTA,
            "--output",
            str(temporario),
            "--dump-header",
            str(pasta / "http.headers.tmp"),
            "--write-out",
            "%{json}",
            args.servidor,
        ]

        if args.ipv6:
            comando.insert(1, "--ipv6")

        servidores = tuple(dict.fromkeys(
            (args.servidor, REGIONAL, ALTERNATIVO)
            if args.contingencia else (args.servidor,)
        ))
        resposta, info, tentativas = consultar(comando, executar, servidores, dormir)
        relatorio["tentativas"] = tentativas
        relatorio["servidor"] = tentativas[-1]["servidor"]

        http = info.get(
            "response_code",
            info.get("http_code"),
        )
        versao = info.get("http_version")

        relatorio["codigo_curl"] = resposta.returncode
        relatorio["status_http"] = (
            http if type(http) is int else None
        )

        verificacao = info.get("ssl_verify_result")
        relatorio["verificacao_tls"] = (
            verificacao
            if type(verificacao) is int
            else None
        )

        duracao = info.get("time_total")
        relatorio["duracao_s"] = (
            duracao if numero(duracao) else None
        )

        relatorio["http_version_negociada"] = (
            versao
            if versao in (
                "0", "1", "1.0", "1.1", "2", "3"
            )
            else None
        )

        ip = info.get("remote_ip")

        if isinstance(ip, str) and ip:
            try:
                relatorio["familia_ip_remota"] = (
                    "IPv"
                    + str(ipaddress.ip_address(ip).version)
                )
            except ValueError:
                pass

        if (
            resposta.returncode != 0
            or type(http) is not int
            or http != 200
        ):
            raise ErroCaptura(
                "consulta_http_nao_concluida"
            )

        if versao not in ("1", "1.0", "1.1"):
            raise ErroCaptura("http1_nao_confirmado")

        if (
            args.ipv6
            and relatorio.get("familia_ip_remota")
            != "IPv6"
        ):
            raise ErroCaptura("ipv6_nao_confirmado")

        relatorio["etapa"] = "validar_fonte"

        with temporario.open("rb") as arquivo:
            bruto = arquivo.read(MAX_BYTES + 1)

        dados = validar_fonte(bruto)

        relatorio["etapa"] = "arquivar_fonte"

        with (pasta / "fonte.json").open("xb") as arquivo:
            arquivo.write(bruto)

        manifesto = {
            "arquivos": {
                "fonte.json": dados["sha256_fonte"],
            },
        }

        with (pasta / "manifesto.json").open(
            "x",
            encoding="utf-8",
        ) as arquivo:
            json.dump(
                manifesto,
                arquivo,
                ensure_ascii=False,
                indent=2,
            )

        # O consumidor do workflow recebe o hash dos mesmos bytes arquivados.
        if os.environ.get("GITHUB_OUTPUT"):
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as arquivo:
                arquivo.write("sha256_fonte=" + dados["sha256_fonte"] + "\n")

        relatorio.update(dados)
        relatorio.update(
            status="ok",
            etapa="concluido",
        )
        codigo = 0

    except ErroCaptura as erro:
        relatorio["erro"] = str(erro)

    except Exception as erro:
        relatorio["erro_tipo"] = type(erro).__name__

    finally:
        temporario.unlink(missing_ok=True)
        (pasta / "http.headers.tmp").unlink(missing_ok=True)

        with (pasta / "relatorio.json").open(
            "x",
            encoding="utf-8",
        ) as arquivo:
            json.dump(
                relatorio,
                arquivo,
                ensure_ascii=False,
                indent=2,
            )

        print(
            json.dumps(
                relatorio,
                ensure_ascii=False,
                indent=2,
            )
        )

    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
