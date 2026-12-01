#!/usr/bin/env python3
"""
Importacao controlada de Eletropostos e tarifas iniciais (conta Admin) no TiDB/MySQL.
- Por padrao roda em modo --dry-run (somente validacao, sem escrita).
- Com --apply: grava postos ('Eletroposto'), ofertas ('recarga_eletrica') e precos iniciais
  ('Recarga Elétrica (kWh)') publicados pela conta administrativa (sem somar Karma).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.database import DatabaseConfigError, get_db_connection

TIPO_COMBUSTIVEL_RECARGA = "Recarga Elétrica (kWh)"
CODIGO_COMBUSTIVEL_RECARGA = "recarga_eletrica"


def carregar_dados(caminho_json: Path) -> list[dict]:
    with caminho_json.open("r", encoding="utf-8") as f:
        dados = json.load(f)
    if not isinstance(dados, list) or not dados:
        raise ValueError("O arquivo JSON deve conter uma lista nao vazia de eletropostos.")
    return dados


def validar_registros(dados: list[dict]) -> None:
    ids_vistos: set[int] = set()
    mapbox_ids: set[str] = set()
    for item in dados:
        if isinstance(item.get("id"), bool):
            raise ValueError(f"ID booleano invalido no JSON: {item.get('id')}")
        posto_id = int(item["id"])
        if posto_id <= 0 or posto_id in ids_vistos:
            raise ValueError(f"ID invalido ou duplicado no JSON: {posto_id}")
        ids_vistos.add(posto_id)

        if item.get("tipo_posto") != "Eletroposto":
            raise ValueError(f"Posto {item.get('nome')} deve ter tipo_posto='Eletroposto'.")

        oferta = item.get("oferta") or {}
        if oferta.get("combustivel_codigo") != CODIGO_COMBUSTIVEL_RECARGA:
            raise ValueError(
                f"Eletroposto {item.get('nome')} deve ofertar '{CODIGO_COMBUSTIVEL_RECARGA}'."
            )

        mid = str(item.get("mapbox_id") or "").strip()
        if not mid or mid in mapbox_ids:
            raise ValueError(f"mapbox_id invalido ou duplicado: {mid}")
        mapbox_ids.add(mid)

        lat, lng = float(item["latitude"]), float(item["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            raise ValueError(f"Coordenadas invalidas em {item.get('nome')}: ({lat}, {lng})")

        ref_kwh = item.get("referencia_kwh")
        if ref_kwh is not None:
            if isinstance(ref_kwh, bool):
                raise ValueError(f"Tarifa kWh booleana invalida em {item.get('nome')}.")
            preco = float(ref_kwh)
            if not (0.01 <= preco <= 25.00):
                raise ValueError(
                    f"Tarifa kWh fora da faixa permitida (0.01..25.00) em {item.get('nome')}: {preco}"
                )


def resolver_conta_admin(cur, admin_id: int | None, admin_email: str) -> tuple[int, str]:
    email_esperado = admin_email.strip().lower()
    if not email_esperado:
        raise ValueError("Informe um --admin-email valido para validar a conta administrativa.")

    if admin_id is not None:
        cur.execute(
            "SELECT id, nome, email, karma, email_verificado FROM usuarios WHERE id = %s LIMIT 1",
            (admin_id,),
        )
        admin_row = cur.fetchone()
        if not admin_row:
            raise ValueError(f"Usuario Admin ID {admin_id} nao encontrado na tabela usuarios.")
        email_banco = str(admin_row.get("email") or "").strip().lower()
        if email_banco != email_esperado:
            raise ValueError(
                f"Divergencia na conta Admin ID {admin_id}: esperado '{email_esperado}', encontrado '{email_banco}'."
            )
    else:
        cur.execute(
            "SELECT id, nome, email, karma, email_verificado FROM usuarios WHERE LOWER(TRIM(email)) = %s LIMIT 2",
            (email_esperado,),
        )
        linhas = cur.fetchall()
        if not linhas:
            raise ValueError(
                f"Nenhuma conta encontrada para o e-mail administrativo '{email_esperado}'."
            )
        if len(linhas) > 1:
            raise ValueError(
                f"Mais de uma conta encontrada para '{email_esperado}'; informe --admin-id explicitamente."
            )
        admin_row = linhas[0]
        email_banco = str(admin_row.get("email") or "").strip().lower()

    if int(admin_row.get("email_verificado") or 0) != 1:
        raise ValueError(
            f"A conta Admin ID {admin_row['id']} ({email_banco}) precisa estar com email_verificado = 1."
        )

    return int(admin_row["id"]), email_banco


def admin_configurado_no_runtime(admin_id: int) -> bool:
    bruto = os.getenv("ADMIN_USUARIO_IDS", "").strip()
    if not bruto:
        return False
    ids = {p.strip() for p in bruto.split(",") if p.strip().isdigit()}
    return str(admin_id) in ids


def emitir_relatorio(relatorio: dict, caminho_relatorio: str | None) -> None:
    texto = json.dumps(relatorio, ensure_ascii=False, indent=2)
    if caminho_relatorio:
        destino = Path(caminho_relatorio)
        if not destino.is_absolute():
            destino = ROOT / destino
        if destino.exists() or destino.suffix.lower() != ".json":
            raise ValueError("Escolha um arquivo .json novo para --relatorio (nao sobrescreve).")
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("x", encoding="utf-8") as arq:
            arq.write(texto + "\n")
    print(texto)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Importador controlado de Eletropostos + Tarifas Admin (Litro de Ouro)"
    )
    parser.add_argument(
        "--json",
        default="scripts/eletropostos_joao_pessoa_seed.json",
        help="Caminho do arquivo JSON de eletropostos",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Executa a gravacao no banco (sem esta flag, roda apenas --dry-run)",
    )
    parser.add_argument(
        "--admin-id",
        type=int,
        default=None,
        help="ID da conta Admin (opcional; se omitido, resolve automaticamente pelo --admin-email)",
    )
    parser.add_argument(
        "--admin-email",
        default="litrodeourooficial@gmail.com",
        help="E-mail esperado da conta Admin para validacao de seguranca",
    )
    parser.add_argument(
        "--relatorio",
        help="Novo arquivo JSON de relatorio; arquivos existentes nao sao sobrescritos.",
    )
    args = parser.parse_args(argv)

    caminho = Path(args.json)
    if not caminho.is_absolute() and not caminho.exists():
        caminho = ROOT / caminho
    if not caminho.is_file():
        print(
            json.dumps(
                {"status": "interrompido", "erro": f"Arquivo JSON nao encontrado: {args.json}"},
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    conn = None
    etapa = "validar_json"
    try:
        if args.relatorio:
            destino_teste = Path(args.relatorio)
            if not destino_teste.is_absolute():
                destino_teste = ROOT / destino_teste
            if destino_teste.exists() or destino_teste.suffix.lower() != ".json":
                raise ValueError("Escolha um arquivo .json novo para --relatorio.")

        dados = carregar_dados(caminho)
        validar_registros(dados)
        com_preco = [d for d in dados if d.get("referencia_kwh") is not None]

        if not args.apply:
            relatorio = {
                "status": "ok",
                "modo": "dry-run",
                "total_eletropostos": len(dados),
                "com_tarifa_kwh": len(com_preco),
                "sem_tarifa_fixa": len(dados) - len(com_preco),
                "admin_id_configurado": args.admin_id,
                "admin_email_esperado": args.admin_email,
                "itens": [
                    {
                        "id": item["id"],
                        "nome": item["nome"],
                        "bairro": item["bairro"],
                        "tipo_combustivel": TIPO_COMBUSTIVEL_RECARGA,
                        "preco_kwh": item.get("referencia_kwh"),
                    }
                    for item in dados
                ],
            }
            emitir_relatorio(relatorio, args.relatorio)
            return 0

        etapa = "abrir_conexao"
        conn = get_db_connection(read_only=False, time_zone="-03:00")
        conn.begin()

        with conn.cursor() as cur:
            etapa = "validar_conta_admin"
            admin_id_resolvido, email_banco = resolver_conta_admin(
                cur,
                args.admin_id,
                args.admin_email,
            )

            etapa = "gravar_eletropostos_e_precos"
            postos_processados = 0
            ofertas_confirmadas = 0
            precos_inseridos = 0
            precos_ja_existentes = 0

            for item in dados:
                horario = item.get("horario") or item.get("horario_funcionamento")
                marca_origem = (
                    item.get("marca_origem")
                    if item.get("marca_origem") in ("osm", "manual")
                    else "manual"
                )

                cur.execute(
                    """
                    INSERT INTO postos (
                        id, mapbox_id, nome, endereco, bairro, cidade, uf,
                        latitude, longitude, horario, tipo_posto, marca, marca_origem
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        nome = VALUES(nome),
                        endereco = VALUES(endereco),
                        bairro = VALUES(bairro),
                        cidade = VALUES(cidade),
                        uf = VALUES(uf),
                        latitude = VALUES(latitude),
                        longitude = VALUES(longitude),
                        horario = VALUES(horario),
                        tipo_posto = VALUES(tipo_posto),
                        marca = VALUES(marca),
                        marca_origem = VALUES(marca_origem)
                    """,
                    (
                        int(item["id"]),
                        item["mapbox_id"],
                        item["nome"],
                        item["endereco"],
                        item["bairro"],
                        item["cidade"],
                        item["uf"],
                        float(item["latitude"]),
                        float(item["longitude"]),
                        horario,
                        "Eletroposto",
                        item.get("marca"),
                        marca_origem,
                    ),
                )
                postos_processados += 1

                cur.execute(
                    "SELECT id FROM postos WHERE mapbox_id = %s LIMIT 1",
                    (item["mapbox_id"],),
                )
                posto_row = cur.fetchone()
                if posto_row is None:
                    raise RuntimeError(
                        f"Posto nao encontrado apos insercao: {item['mapbox_id']}"
                    )
                posto_id = int(posto_row["id"])

                cur.execute(
                    """
                    INSERT INTO postos_combustiveis (
                        posto_id, combustivel_codigo, disponivel_osm, disponivel_manual,
                        manual_atualizado_em, manual_atualizado_por
                    ) VALUES (%s, %s, NULL, 1, UTC_TIMESTAMP(), %s)
                    ON DUPLICATE KEY UPDATE
                        disponivel_manual = 1,
                        manual_atualizado_em = UTC_TIMESTAMP(),
                        manual_atualizado_por = VALUES(manual_atualizado_por)
                    """,
                    (posto_id, CODIGO_COMBUSTIVEL_RECARGA, admin_id_resolvido),
                )
                ofertas_confirmadas += 1

                if item.get("referencia_kwh") is not None:
                    cur.execute(
                        """
                        SELECT id FROM registos_preco
                        WHERE posto_id = %s AND usuario_id = %s AND tipo_combustivel = %s
                        LIMIT 1
                        """,
                        (posto_id, admin_id_resolvido, TIPO_COMBUSTIVEL_RECARGA),
                    )
                    if cur.fetchone():
                        precos_ja_existentes += 1
                    else:
                        cur.execute(
                            """
                            INSERT INTO registos_preco (
                                posto_id, usuario_id, tipo_combustivel, preco,
                                confianca_score, data_registro
                            )
                            VALUES (%s, %s, %s, %s, 1, NOW())
                            """,
                            (
                                posto_id,
                                admin_id_resolvido,
                                TIPO_COMBUSTIVEL_RECARGA,
                                round(float(item["referencia_kwh"]), 2),
                            ),
                        )
                        precos_inseridos += 1

        etapa = "commit"
        conn.commit()
        relatorio = {
            "status": "aplicado",
            "modo": "apply",
            "admin_id": admin_id_resolvido,
            "admin_email": email_banco,
            "admin_configurado_no_runtime": admin_configurado_no_runtime(admin_id_resolvido),
            "karma_adicionado": 0,
            "eventos_alerta_enfileirados": 0,
            "postos_processados": postos_processados,
            "ofertas_recarga_confirmadas": ofertas_confirmadas,
            "precos_kwh_inseridos": precos_inseridos,
            "precos_kwh_ja_existentes": precos_ja_existentes,
        }
        emitir_relatorio(relatorio, args.relatorio)
        return 0

    except (ValueError, DatabaseConfigError) as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        print(
            json.dumps(
                {"status": "interrompido", "etapa": etapa, "erro": str(exc)},
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        print(
            json.dumps(
                {
                    "status": "interrompido",
                    "etapa": getattr(exc, "etapa_banco", etapa),
                    "erro_tipo": type(exc).__name__,
                    "erro": "Falha durante a importacao de eletropostos; transacao revertida (ROLLBACK).",
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())