# Integração em main@9948d62

## back_end/scripts/importar_catalogo_eletropostos.py

```python
"""Prévia e cadastro transacional de eletropostos validados pelo responsável."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.database import get_db_connection, load_config
from services.servicos_postos import administradores

COLUNAS = (
    "mapbox_id", "nome", "endereco", "bairro", "cidade", "uf", "latitude",
    "longitude", "horario", "tipo_posto", "marca", "marca_origem",
)


class RecusaImportacao(ValueError):
    pass


def sem_repetidas(pares):
    resultado = {}
    for chave, valor in pares:
        if chave in resultado:
            raise RecusaImportacao("Chave JSON repetida.")
        resultado[chave] = valor
    return resultado


def recusar_numero(_):
    raise RecusaImportacao("Número JSON não finito.")


def ler_json(caminho):
    with Path(caminho).open("rb") as arquivo:
        bruto = arquivo.read(2 * 1024 * 1024 + 1)
    if len(bruto) > 2 * 1024 * 1024:
        raise RecusaImportacao("Arquivo excede 2 MB.")
    return json.loads(bruto.decode("utf-8-sig"), parse_float=Decimal,
                      parse_constant=recusar_numero, object_pairs_hook=sem_repetidas), bruto


def serializar(valor):
    if isinstance(valor, Decimal) and valor.is_finite():
        return str(valor)
    if isinstance(valor, datetime):
        return valor.isoformat()
    raise TypeError("Valor não serializável.")


def normalizar_json(valor):
    if isinstance(valor, float):
        return serializar(Decimal(str(valor)))
    if isinstance(valor, dict):
        return {chave: normalizar_json(item) for chave, item in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [normalizar_json(item) for item in valor]
    return valor


def canonico(valor):
    return json.dumps(normalizar_json(valor), ensure_ascii=False, sort_keys=True,
                      default=serializar, allow_nan=False)


def salvar(caminho, valor):
    texto = canonico(valor) + "\n"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("x", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(texto)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def texto(valor, limite, opcional=False):
    if opcional and valor is None:
        return None
    if not isinstance(valor, str) or not valor.strip() or len(valor.strip()) > limite:
        raise RecusaImportacao("Campo textual ausente ou fora do limite.")
    if any(ord(c) < 32 or ord(c) == 127 for c in valor):
        raise RecusaImportacao("Texto contém caracteres de controle.")
    return valor.strip()


def coordenada(valor, limite):
    if isinstance(valor, bool) or not isinstance(valor, (int, Decimal)):
        raise RecusaImportacao("Coordenada deve ser numérica.")
    numero = Decimal(valor)
    if not numero.is_finite() or not -limite <= numero <= limite:
        raise RecusaImportacao("Coordenada inválida.")
    return str(numero.quantize(Decimal("0.000001")))


def carregar_fonte(caminho):
    dados, bruto = ler_json(caminho)
    if not isinstance(dados, list) or not 1 <= len(dados) <= 100:
        raise RecusaImportacao("Esperada lista de 1 a 100 eletropostos.")
    itens: list[dict[str, Any]] = []
    chaves = set()
    for linha in dados:
        if not isinstance(linha, dict):
            raise RecusaImportacao("Estação inválida.")
        chave = texto(linha.get("mapbox_id"), 100)
        if not re.fullmatch(r"manual:eletroposto:[a-z0-9_-]+", chave or "") or chave in chaves:
            raise RecusaImportacao("Identificador externo inválido ou duplicado.")
        oferta = linha.get("oferta")
        if not isinstance(oferta, dict) or oferta.get("combustivel_codigo") != "recarga_eletrica":
            raise RecusaImportacao("Produto deve ser recarga elétrica.")
        if type(oferta.get("disponivel_manual")) is not int or oferta["disponivel_manual"] != 1:
            raise RecusaImportacao("Este conjunto exige oferta manual validada positiva.")
        if oferta.get("disponivel_osm") is not None or linha.get("tipo_posto") != "Eletroposto":
            raise RecusaImportacao("Origem ou tipo de estação incompatível.")
        cidade = texto(linha.get("cidade"), 100)
        normal = unicodedata.normalize("NFKD", cidade or "").encode("ascii", "ignore").decode().upper()
        if normal != "JOAO PESSOA" or linha.get("uf") != "PB":
            raise RecusaImportacao("Conjunto limitado a João Pessoa/PB.")
        posto = dict(
            mapbox_id=chave, nome=texto(linha.get("nome"), 100),
            endereco=texto(linha.get("endereco"), 255), bairro=texto(linha.get("bairro"), 100, True),
            cidade=cidade, uf="PB", latitude=coordenada(linha.get("latitude"), 90),
            longitude=coordenada(linha.get("longitude"), 180),
            horario=texto(linha.get("horario") or linha.get("horario_funcionamento"), 255, True),
            tipo_posto="Eletroposto", marca=texto(linha.get("marca"), 120, True), marca_origem="manual",
        )
        referencia = linha.get("referencia_kwh")
        if referencia is not None:
            if type(referencia) not in (int, Decimal):
                raise RecusaImportacao("Referência monetária inválida.")
            referencia = Decimal(referencia)
            if not referencia.is_finite() or not 0 < referencia <= 25:
                raise RecusaImportacao("Referência monetária fora do limite.")
        itens.append(dict(posto=posto, referencia_nao_aplicada=referencia))
        chaves.add(chave)
    return itens, hashlib.sha256(bruto).hexdigest()


def abrir(banco, admin_id, leitura):
    config = load_config()
    if config.database != banco or admin_id not in administradores():
        raise RecusaImportacao("Confira banco esperado e ADMIN_USUARIO_IDS do servidor.")
    identidade = hashlib.sha256(canonico([config.host, config.port, config.user, config.database]).encode()).hexdigest()
    conn = get_db_connection(config=config, read_only=leitura, time_zone="+00:00")
    return conn, identidade


def construir_plano(conn, itens, fonte_sha, identidade, banco, admin_id, aplicar) -> dict[str, Any]:
    with conn.cursor() as c:
        c.execute("SELECT DATABASE() AS banco, VERSION() AS versao")
        destino = c.fetchone()
        if not destino or destino["banco"] != banco or "tidb" not in destino["versao"].lower():
            raise RecusaImportacao("Destino incompatível com o TiDB esperado.")
        c.execute("SELECT TABLE_NAME,ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() "
                  "AND TABLE_NAME IN ('postos','postos_combustiveis','usuarios')")
        engines = {r["TABLE_NAME"]: r["ENGINE"] for r in c.fetchall()}
        if any(str(engines.get(t, "")).lower() != "innodb" for t in ("postos", "postos_combustiveis", "usuarios")):
            raise RecusaImportacao("Tabelas transacionais não confirmadas.")
        c.execute("SELECT INDEX_NAME,NON_UNIQUE,COLUMN_NAME,SEQ_IN_INDEX FROM information_schema.STATISTICS "
                  "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='postos' ORDER BY INDEX_NAME,SEQ_IN_INDEX")
        indices: dict[str, list[dict[str, Any]]] = {}
        for r in c.fetchall():
            indices.setdefault(r["INDEX_NAME"], []).append(r)
        if not any(len(v) == 1 and v[0]["NON_UNIQUE"] == 0 and v[0]["COLUMN_NAME"] == "mapbox_id" for v in indices.values()):
            raise RecusaImportacao("Índice único de identificador externo ausente.")
        c.execute("SELECT unidade FROM combustiveis WHERE codigo='recarga_eletrica'")
        produto = c.fetchone()
        if not produto or produto["unidade"] != "kWh":
            raise RecusaImportacao("Produto/unidade kWh não confirmado.")
        lock = " FOR UPDATE" if aplicar else ""
        c.execute("SELECT id,email_verificado FROM usuarios WHERE id=%s" + lock, (admin_id,))
        usuario = c.fetchone()
        if not usuario or usuario["email_verificado"] != 1:
            raise RecusaImportacao("Conta administrativa verificada não encontrada.")
        decisoes: list[dict[str, Any]] = []
        for item in itens:
            esperado = item["posto"]
            c.execute("SELECT id," + ",".join(COLUNAS) + " FROM postos WHERE mapbox_id=%s" + lock,
                      (esperado["mapbox_id"],))
            rows = c.fetchall()
            if len(rows) > 1:
                raise RecusaImportacao("Identificador externo duplicado no banco.")
            atual = rows[0] if rows else None
            oferta = None
            if atual:
                comparavel = {k: atual[k] for k in COLUNAS}
                for k in ("latitude", "longitude"):
                    comparavel[k] = str(Decimal(str(comparavel[k])).quantize(Decimal("0.000001")))
                if comparavel != esperado:
                    raise RecusaImportacao("Estação existente diverge; revisão individual necessária.")
                c.execute("SELECT posto_id,combustivel_codigo,disponivel_osm,disponivel_manual,"
                          "manual_atualizado_em,manual_atualizado_por FROM postos_combustiveis "
                          "WHERE posto_id=%s AND combustivel_codigo='recarga_eletrica'" + lock, (atual["id"],))
                oferta = c.fetchone()
            decisoes.append(dict(dados=esperado, estado_posto=atual, estado_oferta=oferta,
                                 inserir_posto=atual is None, inserir_oferta=oferta is None,
                                 referencia_nao_aplicada=item["referencia_nao_aplicada"]))
    return dict(versao=1, fonte_sha256=fonte_sha, servidor_sha256=identidade,
                banco=banco, admin_id=admin_id, itens=decisoes)


def gravar(conn, plano):
    mapeamento = []
    with conn.cursor() as c:
        for item in plano["itens"]:
            dados = item["dados"]
            if item["inserir_posto"]:
                c.execute("INSERT INTO postos (" + ",".join(COLUNAS) + ") VALUES (" +
                          ",".join(["%s"] * len(COLUNAS)) + ")", tuple(dados[k] for k in COLUNAS))
                posto_id = c.lastrowid
                if type(posto_id) is not int or posto_id <= 0:
                    raise RecusaImportacao("ID gerado não confirmado.")
            else:
                posto_id = item["estado_posto"]["id"]
            if item["inserir_oferta"]:
                c.execute("INSERT INTO postos_combustiveis (posto_id,combustivel_codigo,disponivel_manual,"
                          "manual_atualizado_por,manual_atualizado_em) "
                          "VALUES (%s,'recarga_eletrica',1,%s,UTC_TIMESTAMP())", (posto_id, plano["admin_id"]))
            mapeamento.append(dict(id=posto_id, mapbox_id=dados["mapbox_id"]))
    return mapeamento


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arquivo", type=Path, default=ROOT / "scripts/eletropostos_joao_pessoa_seed.json")
    parser.add_argument("--banco", required=True)
    parser.add_argument("--admin-id", type=int, required=True)
    parser.add_argument("--plano", type=Path, required=True)
    parser.add_argument("--aplicar", action="store_true")
    parser.add_argument("--sha256")
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--relatorio", type=Path)
    args = parser.parse_args(argv)
    conn = None
    commit_tentado = commit_confirmado = False
    etapa = "validar_arquivos"
    try:
        if args.admin_id <= 0 or not args.banco.strip():
            raise RecusaImportacao("Informe banco e conta válidos.")
        itens, fonte_sha = carregar_fonte(args.arquivo)
        esperado = None
        if args.aplicar:
            if not args.backup or not args.relatorio or not args.sha256:
                raise RecusaImportacao("Aplicação exige hash da prévia, backup e relatório novos.")
            esperado, bruto = ler_json(args.plano)
            if hashlib.sha256(bruto).hexdigest() != args.sha256.lower():
                raise RecusaImportacao("Hash da prévia diverge.")
            instante = datetime.fromisoformat(esperado["gerado_em_utc"])
            agora = datetime.now(timezone.utc)
            if instante.tzinfo is None or not agora - timedelta(hours=24) <= instante <= agora + timedelta(minutes=5):
                raise RecusaImportacao("Prévia expirada ou com data inválida.")
            destinos = [args.backup, args.relatorio]
        else:
            destinos = [args.plano]
        if len({p.resolve() for p in destinos + [args.arquivo, args.plano]}) != len(destinos) + (1 if not args.aplicar else 2):
            raise RecusaImportacao("Caminhos de entrada/saída devem ser distintos.")
        if any(p.exists() or p.suffix.lower() != ".json" for p in destinos):
            raise RecusaImportacao("Escolha arquivos JSON novos.")
        etapa = "conectar_e_conferir"
        conn, identidade = abrir(args.banco, args.admin_id, not args.aplicar)
        if args.aplicar:
            conn.begin()
        plano = construir_plano(conn, itens, fonte_sha, identidade, args.banco, args.admin_id, args.aplicar)
        if args.aplicar:
            if esperado is None or canonico(plano) != canonico(esperado["plano"]):
                raise RecusaImportacao("Fonte, destino ou estado mudou; gere outra prévia.")
            etapa = "salvar_backup"
            salvar(args.backup, dict(plano=plano, plano_sha256=args.sha256, finalidade="estado_anterior"))
            etapa = "gravar_catalogo"
            mapeamento = gravar(conn, plano)
            etapa = "commit"
            commit_tentado = True
            conn.commit()
            commit_confirmado = True
            etapa = "salvar_relatorio"
            salvar(args.relatorio, dict(status="aplicado", fonte_sha256=fonte_sha,
                mapeamento=mapeamento, precos_inseridos=0, karma_adicionado=0, eventos_preco=0))
            print(json.dumps(dict(status="aplicado", postos_inseridos=sum(i["inserir_posto"] for i in plano["itens"]),
                                  ofertas_inseridas=sum(i["inserir_oferta"] for i in plano["itens"]), precos_inseridos=0)))
        else:
            conn.rollback()
            etapa = "salvar_previa"
            digest = salvar(args.plano, dict(gerado_em_utc=datetime.now(timezone.utc).isoformat(), plano=plano))
            print(json.dumps(dict(status="previa", itens=len(itens), sha256_plano=digest,
                                  postos_a_inserir=sum(i["inserir_posto"] for i in plano["itens"]))))
        return 0
    except Exception as erro:
        print(json.dumps(dict(status="aplicado_relatorio_pendente" if commit_confirmado else
                              "resultado_incerto" if commit_tentado else "interrompido",
                              etapa=etapa, erro_tipo=type(erro).__name__, commit_tentado=commit_tentado,
                              commit_confirmado=commit_confirmado,
                              orientacao=str(erro) if isinstance(erro, RecusaImportacao) else "Detalhes de conexão omitidos.",
                              mensagem="Confira o estado antes de repetir; detalhes de conexão omitidos.")))
        return 2
    finally:
        if conn is not None:
            if not commit_confirmado:
                try:
                    conn.rollback()
                except Exception:
                    pass
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())

```

## back_end/scripts/importar_diesel_medio_seed.py

```python
"""Entrada legada desativada: médias não devem virar preços observados."""
import json


def main(argv=None):
    print(json.dumps({
        "status": "legado_desativado",
        "gravacao_habilitada": False,
        "mensagem": 'Média diesel exige fluxo de referência separado; este importador não grava preços observados.',
    }, ensure_ascii=False))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

```

## back_end/scripts/importar_eletropostos_seed.py

```python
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

```

## back_end/scripts/importar_postos_osm.py

```python
"""Catálogo OSM administrativo. Prévia por padrão; nunca atualiza postos existentes."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from services import osm_service as osm
from services.grid_postos import classificar_lugar


def conectar():
    # Importacao tardia: testes somente da fonte nao precisam do MySQL.
    from services.database import get_db_connection

    return get_db_connection(
        time_zone="+00:00",
    )


def salvar_json(caminho, dados):
    """Escreve em arquivo temporário e substitui o destino ao concluir."""
    destino = Path(caminho)

    destino.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporario = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destino.parent,
            prefix=".osm-",
            suffix=".tmp",
            delete=False,
        ) as arquivo:
            temporario = Path(arquivo.name)

            json.dump(
                dados,
                arquivo,
                ensure_ascii=False,
                indent=2,
            )

            arquivo.write("\n")

        os.replace(
            temporario,
            destino,
        )

    finally:
        if (
            temporario is not None
            and temporario.exists()
        ):
            temporario.unlink()


def ler_json(caminho):
    with Path(caminho).open("rb") as arquivo:
        bruto = arquivo.read(
            16 * 1024 * 1024 + 1
        )

    if len(bruto) > 16 * 1024 * 1024:
        raise ValueError(
            "Arquivo excede 16 MiB."
        )

    return json.loads(bruto)


def normalizar_entrada(corpo, bbox=None):
    resultado, descartados = osm.converter_resposta(
        corpo,
        bbox,
    )

    # name deve existir na OSM.
    # Brand/operator isolados nao autorizam inclusao.
    nomes = {}

    for elemento in corpo["elements"]:
        if not isinstance(elemento, dict):
            continue

        tags = elemento.get("tags")

        if isinstance(tags, dict):
            nome = tags.get("name")

            ident = (
                f"osm:{elemento.get('type')}:"
                f"{elemento.get('id')}"
            )

            nomes[ident] = (
                isinstance(nome, str)
                and bool(nome.strip())
            )

    for lugar in resultado.lugares:
        nome = lugar["nome"].strip().casefold()

        lugar["_nome_osm_confirmado"] = (
            nomes.get(lugar["id_externo"], False)
            and nome not in (
                "posto",
                "posto sem nome",
                "eletroposto sem nome",
                "sem nome",
            )
        )

    return resultado.lugares, descartados


def processar_catalogo(
    cursor,
    lugares,
    aplicar=False,
):
    """Somente INSERT de novos com nome. Sem UPDATE, DELETE ou vínculos."""
    unicos = {}
    duplicados = 0

    for lugar in lugares:
        ident = lugar["id_externo"]

        if ident in unicos:
            if unicos[ident] != lugar:
                raise ValueError(
                    "Identificador OSM com dados conflitantes."
                )

            duplicados += 1

        unicos[ident] = lugar

    if len(unicos) > 3000:
        raise ValueError(
            "Catálogo excede o limite administrativo de 3000 elementos."
        )

    # Compara todos os candidatos nomeados ANTES de inserir.
    # Objetos OSM proximos ficam para revisao independentemente da ordem.
    virtuais = {
        "entrada:" + ident: dict(
            lugar,
            id="entrada:" + ident,
            mapbox_id=ident,
        )
        for ident, lugar in unicos.items()
        if lugar.get("_nome_osm_confirmado") is True
    }

    relatorio = {
        "modo": "aplicar" if aplicar else "dry-run",
        "novos": 0,
        "existentes": 0,
        "ambiguos": 0,
        "ignorados": 0,
        "inseridos": 0,
        "vinculados": 0,
        "duplicados_na_entrada": duplicados,
        "itens": [],
    }

    planos = []

    for ident, lugar in unicos.items():
        outros = {
            chave: valor
            for chave, valor in virtuais.items()
            if chave != "entrada:" + ident
        }

        item = classificar_lugar(
            cursor,
            lugar,
            outros,
        )

        item.pop(
            "_registro_vinculo",
            None,
        )

        if (
            item["categoria"] == "novos"
            and lugar.get("_nome_osm_confirmado") is not True
        ):
            item.update(
                categoria="ignorados",
                acao="ignorar_sem_nome",
                motivo="Sem name válido na OSM; não será importado.",
            )

        elif item["acao"] == "vincular":
            item.update(
                acao="manter_sem_vincular",
                motivo=(
                    "Cadastro manual compatível; "
                    "vínculo automático desativado."
                ),
            )

        relatorio[item["categoria"]] += 1
        relatorio["itens"].append(item)

        if item["categoria"] == "novos":
            planos.append(
                (lugar, item)
            )

    if aplicar:
        for lugar, item in planos:
            cursor.execute(
                """
                INSERT INTO postos (
                    mapbox_id,
                    nome,
                    endereco,
                    bairro,
                    cidade,
                    uf,
                    latitude,
                    longitude,
                    horario_funcionamento,
                    tipo_posto
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s
                )
                """,
                (
                    lugar["id_externo"],
                    lugar["nome"],
                    lugar["endereco"],
                    lugar["bairro"],
                    lugar["cidade"],
                    lugar["uf"],
                    lugar["latitude"],
                    lugar["longitude"],
                    lugar["horario_funcionamento"],
                    lugar["tipo_posto"],
                ),
            )

            item["posto_id"] = cursor.lastrowid
            relatorio["inseridos"] += 1

    return relatorio


def executar(
    lugares,
    get_conn=conectar,
    aplicar=False,
):
    conn = get_conn()

    try:
        with conn.cursor() as cursor:
            if aplicar:
                cursor.execute(
                    "SELECT GET_LOCK('litro_osm_batch', 0) AS adquirido"
                )

                linha = cursor.fetchone()

                adquirido = (
                    linha.get("adquirido")
                    if isinstance(linha, dict)
                    else linha[0]
                )

                if adquirido != 1:
                    raise RuntimeError(
                        "Outro importador está ativo."
                    )

            relatorio = processar_catalogo(
                cursor,
                lugares,
                aplicar=aplicar,
            )

        if aplicar:
            conn.commit()
        else:
            conn.rollback()

        return relatorio

    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass

        raise

    finally:
        conn.close()


def main(
    argv=None,
    get_conn=conectar,
):
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    origem = parser.add_mutually_exclusive_group(
        required=True,
    )

    origem.add_argument(
        "--teste-conexao",
        action="store_true",
        help="Consulta mínima, sem MySQL",
    )

    origem.add_argument(
        "--joao-pessoa",
        action="store_true",
        help="Buscar pela área administrativa OSM",
    )

    origem.add_argument(
        "--arquivo",
        help="JSON Overpass salvo anteriormente",
    )

    origem.add_argument(
        "--buscar",
        action="store_true",
        help="Prévia legada por bbox, sem aplicação",
    )

    parser.add_argument(
        "--bbox",
        help=(
            "sul,oeste,norte,leste; "
            "use --bbox=-7.12,-34.87,-7.10,-34.85"
        ),
    )

    modo = parser.add_mutually_exclusive_group()

    modo.add_argument(
        "--somente-fonte",
        action="store_true",
        help="Não conectar ao MySQL",
    )

    modo.add_argument(
        "--dry-run",
        action="store_true",
        help="Prévia no banco; é o padrão",
    )

    modo.add_argument(
        "--aplicar",
        action="store_true",
        help="Inserir apenas novos com nome",
    )

    parser.add_argument(
        "--tentativas",
        type=int,
        choices=range(1, 4),
        default=2,
    )

    parser.add_argument(
        "--max-espera",
        type=int,
        default=120,
    )

    parser.add_argument(
        "--salvar-json",
        help="Salvar resposta bruta para repetição offline",
    )

    parser.add_argument(
        "--relatorio",
        help="Salvar relatório JSON também em arquivo",
    )

    args = parser.parse_args(argv)

    if not 0 <= args.max_espera <= 300:
        parser.error(
            "--max-espera deve estar entre 0 e 300"
        )

    if args.buscar and not args.bbox:
        parser.error(
            "--buscar exige --bbox"
        )

    if args.bbox and not (
        args.buscar or args.arquivo
    ):
        parser.error(
            "--bbox é permitido somente com --buscar ou --arquivo"
        )

    if args.teste_conexao and (
        args.aplicar
        or args.salvar_json
        or args.bbox
    ):
        parser.error(
            "--teste-conexao não importa nem exporta o catálogo"
        )

    try:
        from dotenv import load_dotenv

        load_dotenv(
            BACKEND / ".env"
        )

    except ModuleNotFoundError:
        pass

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    relatorio: dict[str, Any] = {
        "status": "iniciado",
        "fonte": "OpenStreetMap",
        "atribuicao": osm.ATRIBUICAO,
        "licenca_url": osm.LICENCA_URL,
        "iniciado_em_utc": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    codigo = 0

    try:
        if args.relatorio:
            salvar_json(
                args.relatorio,
                relatorio,
            )

        if args.teste_conexao:
            meta = osm.testar_conexao(
                args.tentativas,
                args.max_espera,
            )

            relatorio.update(
                status="ok",
                etapa="teste_conexao",
                mysql_consultado=False,
                **meta,
            )

        else:
            bbox = (
                osm._validar_bbox(
                    args.bbox.split(",")
                )
                if args.bbox
                else None
            )

            municipio = None

            if args.joao_pessoa:
                corpo, meta = osm.buscar_municipio(
                    args.tentativas,
                    args.max_espera,
                )

                municipio = osm.validar_municipio(
                    corpo
                )

                relatorio.update(meta)

            elif args.arquivo:
                corpo = ler_json(
                    args.arquivo
                )

                if (
                    isinstance(corpo, dict)
                    and isinstance(
                        corpo.get("elements"),
                        list,
                    )
                    and any(
                        isinstance(elemento, dict)
                        and elemento.get("type") == "area"
                        for elemento in corpo["elements"]
                    )
                ):
                    municipio = osm.validar_municipio(
                        corpo
                    )

                # JSON antigo sem area: somente previa dentro da caixa legada.
                if municipio is None and bbox is None:
                    bbox = osm.area_configurada()

            else:
                if bbox is None:
                    raise ValueError(
                        "Informe --joao-pessoa, --arquivo ou --bbox."
                    )

                a, b, c, d = osm.area_configurada()

                if not (
                    a <= bbox[0] < bbox[2] <= c
                    and b <= bbox[1] < bbox[3] <= d
                ):
                    raise ValueError(
                        "Bbox fora da área de prévia configurada."
                    )

                corpo, meta = osm.consultar_com_contingencia(
                    osm.montar_consulta(bbox),
                    args.tentativas,
                    args.max_espera,
                )

                relatorio.update(meta)

            if args.aplicar and municipio is None:
                raise ValueError(
                    "Aplicação exige resposta com a área "
                    "administrativa de João Pessoa."
                )

            lugares, descartados = normalizar_entrada(
                corpo,
                bbox,
            )

            if municipio and not lugares:
                raise ValueError(
                    "A área foi encontrada, "
                    "mas nenhum posto válido foi recebido."
                )

            relatorio.update(
                municipio=municipio,
                total_lidos=len(lugares),
                descartados_na_leitura=descartados,
                escopo_validado=(
                    "area_osm"
                    if municipio
                    else "previa_bbox"
                ),
            )

            if args.salvar_json:
                salvar_json(
                    args.salvar_json,
                    corpo,
                )

            if args.somente_fonte:
                relatorio.update(
                    status="ok",
                    etapa="somente_fonte",
                    mysql_consultado=False,
                    nomeados=sum(
                        lugar["_nome_osm_confirmado"]
                        for lugar in lugares
                    ),
                )

            else:
                relatorio["gravacao_solicitada"] = args.aplicar

                resultado = executar(
                    lugares,
                    get_conn=get_conn,
                    aplicar=args.aplicar,
                )

                relatorio.update(
                    resultado,
                    status="ok",
                    mysql_consultado=True,
                )

    except osm.OSMIndisponivel as erro:
        codigo = 2

        relatorio.update(
            status="falha_fonte",
            erro=str(erro),
            status_http=erro.status_http,
        )

    except Exception as erro:
        codigo = 3

        relatorio.update(
            status="falha",
            tipo_erro=type(erro).__name__,
        )

        if isinstance(erro, ValueError):
            relatorio["orientacao"] = (
                "Confira argumentos, JSON, área "
                "e variáveis de configuração."
            )

        if args.aplicar:
            relatorio["gravacao"] = (
                "nao_confirmada_verifique_banco_antes_de_repetir"
            )

        logging.error(
            "Rotina interrompida: tipo=%s. "
            "Dados de conexão foram omitidos.",
            type(erro).__name__,
        )

    relatorio["finalizado_em_utc"] = datetime.now(
        timezone.utc
    ).isoformat()

    print(
        json.dumps(
            relatorio,
            ensure_ascii=False,
            indent=2,
        )
    )

    if args.relatorio:
        try:
            salvar_json(
                args.relatorio,
                relatorio,
            )

        except OSError:
            logging.error(
                "Não foi possível salvar o relatório; "
                "confira a saída do terminal."
            )

            codigo = 3

    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
```

## back_end/scripts/seed_diesel_medio_joao_pessoa.sql

```sql
-- SCRIPT LEGADO DESATIVADO EM 01/12/2026.
-- Nenhum comando de gravacao permanece neste arquivo.
-- Usar a previa de importar_catalogo_eletropostos.py para cadastro.
-- Medias/referencias nao devem ser gravadas como precos observados.

```

## back_end/scripts/seed_eletropostos_joao_pessoa.sql

```sql
-- SCRIPT LEGADO DESATIVADO EM 01/12/2026.
-- Nenhum comando de gravacao permanece neste arquivo.
-- Usar a previa de importar_catalogo_eletropostos.py para cadastro.
-- Medias/referencias nao devem ser gravadas como precos observados.

```

## back_end/tests/test_completar_catalogo_osm.py

```python
"""Regras de enriquecimento e guardas locais; nao conecta a servicos externos."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from typing import Any
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import completar_catalogo_osm as cli


def posto(ident: int = 5, externo: str | None = "osm:node:100", **alteracoes: Any) -> dict[str, Any]:
    return dict(id=ident, mapbox_id=externo, nome="Posto fonte", latitude=-7.11,
                longitude=-34.86, tipo_posto="Convencional", marca=None, marca_origem=None,
                **alteracoes)


def fonte(marca: str | None = "Shell", ofertas: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"elementos": {"osm:node:100": {"marca": marca, "ofertas": ofertas or {}, "avisos": []}}}


class TagsTests(unittest.TestCase):
    def test_alias_etanol_explicito(self):
        for k in ("fuel:ethanol", "fuel:etanol_comum"):
            self.assertEqual(cli.ofertas_explicitas({k: "yes"})[0], {"etanol": 1})

    def test_ausencia_preserva_desconhecidos(self):
        self.assertEqual(cli.ofertas_explicitas({"amenity": "fuel"})[0], {})

    def test_gasoline_octanagem_e_e10_nao_distinguem_aditivacao(self):
        ofertas, avisos = cli.ofertas_explicitas({"fuel:gasoline": "yes", "fuel:octane_87": "yes", "fuel:e10": "yes"})
        self.assertEqual(ofertas, {})
        self.assertEqual(len(avisos), 3)

    def test_produto_explicito_comum_e_aditivada_separados(self):
        self.assertEqual(cli.ofertas_explicitas({"fuel:gasolina_comum": "yes", "fuel:gasolina_aditivada": "no"})[0],
                         {"gasolina_comum": 1, "gasolina_aditivada": 0})

    def test_cng_e_gnv_mas_ar_comprimido_e_lpg_nao(self):
        self.assertEqual(cli.ofertas_explicitas({"fuel:cng": "yes", "compressed_air": "yes", "fuel:lpg": "yes"})[0], {"gnv": 1})
        self.assertEqual(cli.ofertas_explicitas({"compressed_air": "yes", "fuel:lpg": "yes"})[0], {})

    def test_diesel_subtipo_positivo_confirma_categoria(self):
        self.assertEqual(cli.ofertas_explicitas({"fuel:diesel_s10": "yes", "fuel:diesel_s500": "no"})[0], {"diesel": 1})

    def test_subtipos_negativos_nao_negam_todo_diesel(self):
        self.assertEqual(cli.ofertas_explicitas({"fuel:diesel_s10": "no", "fuel:diesel_s500": "no"})[0], {})

    def test_categoria_negativa_explicita(self):
        self.assertEqual(cli.ofertas_explicitas({"fuel:diesel": "no"})[0], {"diesel": 0})

    def test_conflito_diesel_nao_e_inventado(self):
        ofertas, avisos = cli.ofertas_explicitas({"fuel:diesel": "no", "fuel:diesel_s10": "yes"})
        self.assertEqual(ofertas, {})
        self.assertTrue(avisos)

    def test_conflito_entre_aliases_preserva_desconhecido(self):
        self.assertEqual(cli.ofertas_explicitas({"fuel:ethanol": "yes", "fuel:etanol_comum": "no"})[0], {})

    def test_valores_nao_reconhecidos_nao_viram_sim(self):
        for v in (None, 1, True, "sometimes", ""):
            self.assertEqual(cli.ofertas_explicitas({"fuel:ethanol": v})[0], {})

    def test_eletroposto_explicito_e_conflito(self):
        self.assertEqual(cli.ofertas_explicitas({"amenity": "charging_station"})[0], {"recarga_eletrica": 1})
        self.assertEqual(cli.ofertas_explicitas({"amenity": "charging_station", "fuel:electricity": "no"})[0], {})


class PlanoTests(unittest.TestCase):
    def test_so_id_externo_exato_sem_vinculos_por_nome(self):
        plano, encontrados = cli.planejar(fonte(ofertas={"etanol": 1}), [posto(externo=None)], [])
        self.assertEqual((plano, encontrados), ([], 0))

    def test_marca_e_oferta_sao_operacoes_independentes(self):
        plano, encontrados = cli.planejar(fonte(ofertas={"etanol": 1}), [posto()], [])
        self.assertEqual(encontrados, 1)
        self.assertEqual([p["tipo"] for p in plano], ["marca", "oferta_osm"])

    def test_preserva_marca_existente_e_origem_manual(self):
        for marca, origem in (("Marca revisada", "manual"), ("Marca antiga", "osm"), (None, "manual")):
            p = posto(); p.update(marca=marca, marca_origem=origem)
            self.assertEqual(cli.planejar(fonte(), [p], [])[0], [])

    def test_preserva_estados_existentes_inclusive_nao(self):
        for manual, osm in ((0, None), (1, None), (None, 0), (None, 1), (0, 1)):
            atual = dict(posto_id=5, combustivel_codigo="etanol", disponivel_manual=manual, disponivel_osm=osm)
            plano, _ = cli.planejar(fonte(marca=None, ofertas={"etanol": 1}), [posto()], [atual])
            self.assertEqual(plano, [])

    def test_atualiza_linha_desconhecida_sem_inserir_duplicata(self):
        atual = dict(posto_id=5, combustivel_codigo="etanol", disponivel_manual=None, disponivel_osm=None)
        plano, _ = cli.planejar(fonte(marca=None, ofertas={"etanol": 1}), [posto()], [atual])
        self.assertEqual(len(plano), 1)
        self.assertTrue(plano[0]["existe"])

    def test_oferta_ausente_nao_gera_linhas_falsas(self):
        self.assertEqual(cli.planejar(fonte(marca=None), [posto()], [])[0], [])

    def test_duplicidade_local_bloqueia(self):
        with self.assertRaises(cli.ErroCatalogo):
            cli.planejar(fonte(), [posto(), posto(ident=6)], [])

    def fixtures(self) -> list[dict[str, Any]]:
        return [dict(id=i, mapbox_id=None, nome=n, latitude=lat, longitude=lon, tipo_posto=t, marca=None, marca_origem=None)
                for i, (n, lat, lon, t, _) in cli.FIXTURES.items()]

    def test_fixtures_sao_opcionais_e_nao_derivadas_dos_precos(self):
        fixtures = self.fixtures()
        self.assertEqual(cli.planejar(fonte(marca=None), fixtures, [])[0], [])
        plano, _ = cli.planejar(fonte(marca=None), fixtures, [], True)
        self.assertEqual(len(plano), 5)
        self.assertTrue(all(p["tipo"] == "oferta_teste" for p in plano))
        self.assertTrue(any(p["posto_id"] == 4 for p in plano))

    def test_fixtures_alteradas_bloqueiam_antes_da_escrita(self):
        for campo, valor in (("nome", "Posto real"), ("latitude", -8), ("mapbox_id", "osm:node:100"), ("tipo_posto", "Eletroposto")):
            fixtures = self.fixtures(); fixtures[0][campo] = valor
            with self.subTest(campo=campo), self.assertRaises(cli.ErroCatalogo):
                cli.planejar(fonte(), fixtures, [], True)


class FonteCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "fonte.json"
        self.corpo = {"osm3s": {"timestamp_osm_base": "2026-11-11T03:05:04Z"}, "elements": [
            {"type": "area", "id": 3600301405, "tags": {"IBGE:GEOCODIGO": "2507507", "boundary": "administrative", "admin_level": "8"}},
            {"type": "node", "id": 100, "lat": -7.11, "lon": -34.86,
             "tags": {"amenity": "fuel", "name": "Posto fonte", "brand": "BR", "fuel:ethanol": "yes"}}]}
        self.escrever()

    def escrever(self):
        self.path.write_text(json.dumps(self.corpo), encoding="utf-8")

    def rodar(self, argumentos):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = cli.main(["--arquivo", str(self.path), *argumentos])
        return codigo, json.loads(saida.getvalue())

    def test_fonte_normaliza_bandeira_e_data_utc(self):
        f = cli.carregar_fonte(self.path)
        self.assertEqual(f["elementos"]["osm:node:100"]["marca"], "Petrobras")
        self.assertEqual(str(f["data_base_utc"]), "2026-11-11 03:05:04")

    def test_sha_divergente_bloqueia_antes_de_conectar(self):
        with patch.object(cli, "conectar_local") as conectar:
            codigo, _ = self.rodar(["--sha256", "0" * 64])
            self.assertEqual(codigo, 1); conectar.assert_not_called()

    def test_area_ausente_bloqueia_antes_de_conectar(self):
        self.corpo["elements"].pop(0); self.escrever()
        with patch.object(cli, "conectar_local") as conectar:
            self.assertEqual(self.rodar([])[0], 1); conectar.assert_not_called()

    def test_data_sem_fuso_rejeitada(self):
        self.corpo["osm3s"]["timestamp_osm_base"] = "2026-11-11T03:05:04"; self.escrever()
        with self.assertRaises(cli.ErroCatalogo): cli.carregar_fonte(self.path)

    def test_id_conflitante_rejeitado(self):
        outro = copy.deepcopy(self.corpo["elements"][1]); outro["tags"]["brand"] = "Shell"
        self.corpo["elements"].append(outro); self.escrever()
        with self.assertRaises(cli.ErroCatalogo): cli.carregar_fonte(self.path)

    def test_somente_fonte_nao_consulta_mysql(self):
        with patch.object(cli, "conectar_local") as conectar:
            codigo, r = self.rodar(["--somente-fonte"])
            self.assertEqual(codigo, 0); self.assertFalse(r["mysql_consultado"]); conectar.assert_not_called()

    def test_padrao_e_previa_sem_gravacao(self):
        with patch.object(cli, "conectar_local") as conectar, patch.object(cli, "executar", return_value={"status": "ok"}) as executar:
            self.assertEqual(self.rodar([])[0], 0)
            conectar.assert_called_once_with(False)
            self.assertFalse(executar.call_args.args[2])

    def test_aplicar_exige_todos_guardas_antes_de_conectar(self):
        for argumentos in (["--aplicar"], ["--aplicar", "--banco", "online"], ["--aplicar", "--banco", cli.BANCO, "--sha256", "0" * 64]):
            with patch.object(cli, "conectar_local") as conectar:
                self.assertEqual(self.rodar(argumentos)[0], 1); conectar.assert_not_called()

    def test_configuracao_online_bloqueia_antes_da_conexao(self):
        from services.database import DatabaseConfig
        config = DatabaseConfig("online.example", 3306, "litro_local", "nao-real", cli.BANCO)
        with patch.object(cli, "load_config", return_value=config), patch.object(cli, "get_db_connection") as conectar, patch.dict(os.environ, {"LDO_DOCKER_LOCAL": "1", "DATABASE_URL": ""}):
            with self.assertRaises(cli.ErroCatalogo): cli.conectar_local()
            conectar.assert_not_called()

    def test_conexao_sem_tls_verificado_e_rejeitada(self):
        from services.database import DatabaseConfig
        config = DatabaseConfig("db", 3306, "litro_local", "nao-real", cli.BANCO)
        conn = Mock(_sock=None)
        with patch.object(cli, "load_config", return_value=config), patch.object(cli, "get_db_connection", return_value=conn), patch.dict(os.environ, {"LDO_DOCKER_LOCAL": "1", "DATABASE_URL": ""}):
            with self.assertRaises(cli.ErroCatalogo): cli.conectar_local()
            conn.close.assert_called_once()

    def test_backup_exclusivo_preserva_arquivo_anterior(self):
        destino = Path(self.tmp.name) / "antes.json"
        cli.salvar_backup(destino, {"antes": "preservar"})
        with self.assertRaises(FileExistsError): cli.salvar_backup(destino, {"antes": "sobrescrever"})
        self.assertEqual(json.loads(destino.read_text()), {"antes": "preservar"})

    def test_backup_relativo_e_rejeitado(self):
        with self.assertRaises(cli.ErroCatalogo): cli.salvar_backup("antes.json", {})


if __name__ == "__main__":
    unittest.main()
```

## back_end/tests/test_ia.py

```python
"""Testa app/rotas/ia.py com Flask real, Pillow real e SDK/banco/Dropbox simulados."""
import io, os, sys, types, logging
from functools import wraps
from typing import Any 
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, BASE)
logging.disable(logging.CRITICAL)

def _pkg(nome, caminho):
    m = types.ModuleType(nome); m.__path__ = [caminho]; sys.modules[nome] = m; return m
_pkg("app", os.path.join(BASE, "app")); _pkg("app.rotas", os.path.join(BASE, "app", "rotas")); _pkg("app.utils", os.path.join(BASE, "app", "utils"))
db: Any = types.ModuleType("app.db")
dec = types.ModuleType("app.utils.decorator")
USUARIO = [7]
def token_required(f):
    @wraps(f)
    def w(*a, **k): return f(USUARIO[0], *a, **k)
    return w
dec: Any = types.ModuleType("app.utils.decorator")
db.get_db_connection = lambda: None
dec.token_required = token_required
sys.modules.update({"app.db": db, "app.utils.decorator": dec})
# ---- SDK google-genai simulado
class _Obj:
    def __init__(self, **kw): self.__dict__.update(kw)
class Part(_Obj):
    @staticmethod
    def from_bytes(data, mime_type): return Part(data=data, mime_type=mime_type)
gtypes = types.ModuleType("google.genai.types")
gtypes: Any = types.ModuleType("google.genai.types")
gtypes.GenerateContentConfig = lambda **kw: _Obj(**kw)
gtypes.ThinkingConfig = lambda **kw: _Obj(**kw)
gtypes.HttpOptions = lambda **kw: _Obj(**kw)
gtypes.Part = Part
chamadas, clientes = [], []
RESP = {"texto": '{"Gasolina Comum": 6.29, "Etanol": 4.59}', "erro": None}
class _Modelos:
    def generate_content(self, model, contents, config):
        chamadas.append(_Obj(model=model, contents=contents, config=config))
        if RESP["erro"]: raise RESP["erro"]
        return _Obj(text=RESP["texto"])
class Client:
    def __init__(self, api_key, http_options): clientes.append(_Obj(api_key=api_key, http_options=http_options)); self.models = _Modelos()
genai: Any = types.ModuleType("google.genai")
google: Any = types.ModuleType("google")
genai.Client, genai.types, google.genai = Client, gtypes, genai
sys.modules.update({"google": google, "google.genai": genai, "google.genai.types": gtypes})

uploads = []
dbx = types.ModuleType("services.dropbox_services")
def upload_foto_totem(stream, nome): 
    uploads.append((stream.read(), nome)); return "https://dropbox/prova.jpg"
dbx: Any = types.ModuleType("services.dropbox_services")
dbx.upload_foto_totem = upload_foto_totem
sys.modules["services.dropbox_services"] = dbx
os.environ["GEMINI_API_KEY"] = "chave-teste"
from flask import Flask
from PIL import Image
from app.rotas import ia as IA

app = Flask(__name__); app.register_blueprint(IA.ia_bp, url_prefix="/ia"); cli = app.test_client()

class Cur:
    def __init__(self, r): self.r = r
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, s, p=()): pass
    def fetchone(self): return self.r
class Conn:
    open = True
    def __init__(self, r): self.r = r
    def cursor(self): return Cur(self.r)
    def close(self): self.open = False
POSTO = {"latitude": -7.1149075, "longitude": -34.86109731, "tipo_posto": "Convencional"}
IA.get_db_connection = lambda: Conn(POSTO)

def jpeg(w=3000, h=2000, orientacao=None):
    img = Image.new("RGB", (w, h), (200, 30, 30)); buf = io.BytesIO()
    if orientacao:
        ex = img.getexif(); ex[0x0112] = orientacao; img.save(buf, "JPEG", exif=ex)
    else:
        img.save(buf, "JPEG")
    return buf.getvalue()

def enviar(foto=None, **campos):
    form: dict[str, Any] = {"posto_id": "1", "latitude": "-7.1150", "longitude": "-34.8611", "precisao_m": "10"}
    form.update(campos); form = {k: v for k, v in form.items() if v != "__remover__"}
    if foto is not False: form["foto"] = (io.BytesIO(foto if foto is not None else jpeg(400, 300)), "t.jpg")
    return cli.post("/ia/ler-totem", data=form, content_type="multipart/form-data")

def zerar():
    chamadas.clear(); uploads.clear(); IA._uso.clear(); IA.LIMITE_POR_HORA = 12
    RESP.update(texto='{"Gasolina Comum": 6.29, "Etanol": 4.59}', erro=None)
    IA.get_db_connection = lambda: Conn(POSTO); IA.MODELO = "gemini-3.1-pro-preview"; IA.NIVEL_RACIOCINIO = ""

# ---------- sucesso: modelo, JSON, imagem reduzida, prova guardada
zerar(); r = enviar(jpeg(), guardar_comprovante="true")
assert r.status_code == 200, r.get_json()
j = r.get_json(); assert j == {"sucesso": True, "precos": {"Gasolina Comum": 6.29, "Etanol": 4.59}, "foto_url": "https://dropbox/prova.jpg"}
c = chamadas[0]
assert c.model == "gemini-3.1-pro-preview" and c.config.response_mime_type == "application/json"
assert not hasattr(c.config, "thinking_config") and not hasattr(c.config, "temperature")   # padrão da API (high) e temperatura intocada
img_enviada = Image.open(io.BytesIO(c.contents[0].data)); assert max(img_enviada.size) == 1600 and c.contents[0].mime_type == "image/jpeg"
assert Image.open(io.BytesIO(uploads[0][0])).size == img_enviada.size and uploads[0][1] == "totem.jpg"
assert clientes[0].api_key == "chave-teste" and clientes[0].http_options.timeout == 45000

# Sem consentimento explícito, não guarda comprovante mesmo após OCR válido.
for opcao in ("__remover__", "false", "1", "sim"):
    zerar(); r = enviar(guardar_comprovante=opcao)
    assert r.status_code == 200 and r.get_json()["foto_url"] is None and not uploads

# nível de raciocínio explícito e modelo configurável por ambiente
zerar(); IA.NIVEL_RACIOCINIO = "high"; IA.MODELO = "outro-modelo"; enviar()
assert chamadas[0].config.thinking_config.thinking_level == "high" and chamadas[0].model == "outro-modelo"
zerar(); IA.NIVEL_RACIOCINIO = "banana"; enviar(); assert not hasattr(chamadas[0].config, "thinking_config")   # valor inválido é ignorado

# foto de celular com rotação EXIF vem "em pé" para o modelo
zerar(); enviar(jpeg(200, 100, orientacao=6)); assert Image.open(io.BytesIO(chamadas[0].contents[0].data)).size == (100, 200)

# ---------- geofencing ANTES de gastar IA/Dropbox
zerar()
for campos, codigo, status in [({"latitude": "-6.9", "longitude": "-34.8611"}, "FORA_DO_RAIO", 403),
                               ({"latitude": "__remover__", "longitude": "__remover__"}, "GPS_AUSENTE", 400),
                               ({"latitude": "abc"}, "GPS_INVALIDO", 400),
                               ({"precisao_m": "900"}, "GPS_IMPRECISO", 422),
                               ({"simulada": "true"}, "GPS_SIMULADO", 403)]:
    r = enviar(**campos); assert (r.status_code, r.get_json()["codigo"]) == (status, codigo), (campos, r.get_json())
assert not chamadas and not uploads, "NÃO pode chamar Gemini nem Dropbox quando a localização é recusada"

# posto: ausente, inválido, inexistente, eletroposto
zerar(); assert enviar(posto_id="__remover__").status_code == 400 and enviar(posto_id="x").status_code == 400
IA.get_db_connection = lambda: Conn(None); assert enviar().status_code == 404
IA.get_db_connection = lambda: Conn({**POSTO, "tipo_posto": "Eletroposto"}); assert enviar().status_code == 400
def banco_quebrado(): raise RuntimeError("segredo-do-banco")
IA.get_db_connection = banco_quebrado; r = enviar(); assert r.status_code == 500 and "segredo" not in r.get_data(as_text=True)
assert not chamadas

# ---------- foto
zerar(); assert enviar(foto=False).status_code == 400
assert enviar(foto=b"").status_code == 400
assert enviar(foto=b"isto nao e imagem").status_code == 400
big = b"\xff\xd8" + b"0" * (IA.TAMANHO_MAX_FOTO + 10); r = enviar(foto=big); assert r.status_code == 413
r = cli.post("/ia/ler-totem", data=b"x", content_type="multipart/form-data", environ_overrides={"CONTENT_LENGTH": str(IA.TAMANHO_MAX_REQUISICAO + 1)})
assert r.status_code == 413, r.status_code      # recusado só pelo cabeçalho, sem ler o corpo
assert not chamadas

# ---------- limite de uso por utilizador
zerar(); IA.LIMITE_POR_HORA = 2
assert enviar().status_code == 200 and enviar().status_code == 200
r = enviar(); assert r.status_code == 429 and r.get_json()["codigo"] == "LIMITE_IA" and len(chamadas) == 2
USUARIO[0] = 8; assert enviar().status_code == 200; USUARIO[0] = 7          # outro utilizador não é afetado
IA.LIMITE_POR_HORA = 0; assert enviar().status_code == 200                  # 0 desativa

# ---------- respostas da IA
zerar(); RESP["texto"] = '```json\n{"Diesel": "R$ 4,55", "Etanol": 4.59}\n```'; r = enviar()
assert r.get_json()["precos"] == {"Etanol": 4.59, "Diesel": 4.55}            # cerca markdown e "R$ 4,55" tratados
zerar(); RESP["texto"] = 'Claro! Aqui está: {"Gasolina Comum": 5.89} espero ajudar'; assert enviar().get_json()["precos"] == {"Gasolina Comum": 5.89}
zerar(); RESP["texto"] = '{"Gasolina Comum": 589, "Etanol": 0.5, "Diesel": null, "GNV": 4.0, "Gasolina Aditivada": true}'
r = enviar(); assert r.status_code == 422 and r.get_json()["codigo"] == "LEITURA_VAZIA" and not uploads   # valores absurdos/chaves alheias descartados; sem prova
zerar(); RESP["texto"] = '{"Gasolina Comum": 589, "Etanol": 4.59}'; assert enviar().get_json()["precos"] == {"Etanol": 4.59}
for ruim in ["não sei", "", None, "[1,2]", '"texto"', "{quebrado"]:
    zerar(); RESP["texto"] = ruim; r = enviar(); assert r.status_code == 422 and not uploads, ruim

# ---------- falhas do Gemini / Dropbox
class ErroApi(Exception):
    def __init__(self, code): super().__init__("detalhe interno com chave"); self.code = code
for erro in [ErroApi(404), ErroApi(503), TimeoutError("lento")]:
    zerar(); RESP["erro"] = erro; r = enviar()
    assert r.status_code == 502 and "chave" not in r.get_data(as_text=True) and not uploads
zerar(); dbx.upload_foto_totem = lambda s, n: (_ for _ in ()).throw(RuntimeError("dropbox fora"))
IA.upload_foto_totem = dbx.upload_foto_totem; r = enviar(guardar_comprovante="true")
assert r.status_code == 200 and r.get_json()["foto_url"] is None             # a leitura não se perde por falha do cofre
print("ia.py: todos os testes passaram")
```

## back_end/tests/test_importadores_seed.py

```python
"""Contrato novo: catálogo validado e nenhuma média como preço observado."""
import contextlib
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import importar_catalogo_eletropostos as cli
from scripts import importar_diesel_medio_seed, importar_eletropostos_seed


class Banco:
    def __init__(self):
        self.salvo: dict[str, Any] = dict(postos={}, ofertas={})
        self.trabalho = copy.deepcopy(self.salvo)
        self.sql = []
        self.lastrowid = 0
        self.rows = []
        self.commits = self.rollbacks = self.fechamentos = 0
        self.banco, self.versao = "ensaio", "TiDB simulado"
        self.engine, self.unico, self.verificado = "InnoDB", True, 1
        self.unidade = "kWh"
        self.falhar_insert = self.commit_incerto = False

    def begin(self):
        self.trabalho = copy.deepcopy(self.salvo)

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def fetchall(self):
        return copy.deepcopy(self.rows)

    def fetchone(self):
        return copy.deepcopy(self.rows[0]) if self.rows else None

    def execute(self, sql, params=()):
        q = " ".join(sql.split())
        self.sql.append((q, params))
        self.rows = []
        for proibido in ("registos_preco", "historico_karma", "eventos_preco", "UPDATE ", "DELETE ", "CREATE ", "ALTER "):
            if proibido in q:
                raise AssertionError("SQL fora do contrato de catálogo.")
        if q.startswith("SELECT DATABASE()"):
            self.rows = [dict(banco=self.banco, versao=self.versao)]
        elif "information_schema.TABLES" in q:
            self.rows = [dict(TABLE_NAME=t, ENGINE=self.engine) for t in ("postos", "postos_combustiveis", "usuarios")]
        elif "information_schema.STATISTICS" in q:
            self.rows = [dict(INDEX_NAME="uq_chave", NON_UNIQUE=0, COLUMN_NAME="mapbox_id", SEQ_IN_INDEX=1)] if self.unico else []
        elif "FROM combustiveis" in q:
            self.rows = [dict(unidade=self.unidade)]
        elif "FROM usuarios" in q:
            self.rows = [dict(id=params[0], email_verificado=self.verificado)]
        elif "FROM postos WHERE" in q:
            self.rows = [p for p in self.trabalho["postos"].values() if p["mapbox_id"] == params[0]]
        elif "FROM postos_combustiveis" in q:
            oferta = self.trabalho["ofertas"].get(params[0])
            self.rows = [oferta] if oferta else []
        elif q.startswith("INSERT INTO postos ("):
            campos = q.split("(", 1)[1].split(")", 1)[0].split(",")
            assert "id" not in campos
            if self.falhar_insert and self.trabalho["postos"]:
                raise RuntimeError("falha-sintetica")
            self.lastrowid = max([1000, *self.trabalho["postos"]]) + 1
            self.trabalho["postos"][self.lastrowid] = dict(zip(cli.COLUNAS, params), id=self.lastrowid)
        elif q.startswith("INSERT INTO postos_combustiveis"):
            self.trabalho["ofertas"][params[0]] = dict(posto_id=params[0], combustivel_codigo="recarga_eletrica",
                disponivel_osm=None, disponivel_manual=1, manual_atualizado_por=params[1],
                manual_atualizado_em=datetime(2026, 12, 1))
        else:
            raise AssertionError("SQL inesperado.")

    def commit(self):
        self.commits += 1
        self.salvo = copy.deepcopy(self.trabalho)
        if self.commit_incerto:
            raise RuntimeError("resposta-sintetica-perdida")

    def rollback(self):
        self.rollbacks += 1
        self.trabalho = copy.deepcopy(self.salvo)

    def close(self):
        self.fechamentos += 1


class ImportadoresSeedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fonte, self.plano = self.root / "fonte.json", self.root / "plano.json"
        self.backup, self.relatorio = self.root / "antes.json", self.root / "depois.json"
        self.dados = [dict(id=56, mapbox_id="manual:eletroposto:teste", nome="Estação de teste",
            endereco="Rua de teste, 1", bairro="Centro", cidade="João Pessoa", uf="PB",
            latitude=-7.12, longitude=-34.88, horario_funcionamento="24 horas", tipo_posto="Eletroposto",
            marca="Rede de teste", oferta=dict(combustivel_codigo="recarga_eletrica", disponivel_manual=1,
            disponivel_osm=None), referencia_kwh=2.15)]
        self.atualizar_fonte()
        self.db = Banco()
        self.patch_abrir = patch.object(cli, "abrir", return_value=(self.db, "servidor-sintetico"))
        self.abrir = self.patch_abrir.start()
        self.addCleanup(self.patch_abrir.stop)

    def atualizar_fonte(self):
        self.fonte.write_text(json.dumps(self.dados, ensure_ascii=False), encoding="utf-8")

    def executar(self, aplicar=False, extra=()):
        args = ["--arquivo", str(self.fonte), "--banco", "ensaio", "--admin-id", "7", "--plano", str(self.plano)]
        if aplicar:
            digest = hashlib.sha256(self.plano.read_bytes()).hexdigest()
            args += ["--aplicar", "--sha256", digest, "--backup", str(self.backup), "--relatorio", str(self.relatorio)]
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = cli.main([*args, *extra])
        return codigo, json.loads(saida.getvalue())

    def previa(self):
        self.assertEqual(self.executar()[0], 0)

    def test_previa_nao_grava_e_preserva_referencia_fora_do_preco(self):
        self.previa()
        p = json.loads(self.plano.read_text(encoding="utf-8"))
        self.assertEqual(p["plano"]["itens"][0]["referencia_nao_aplicada"], "2.15")
        self.assertEqual(self.db.salvo["postos"], {})
        self.assertEqual(self.db.commits, 0)
        self.assertTrue(all(q.startswith("SELECT ") for q, _ in self.db.sql))

    def test_insercao_usa_id_gerado_backup_e_nenhum_preco(self):
        self.previa()
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 0)
        self.assertEqual(r["precos_inseridos"], 0)
        self.assertEqual(list(self.db.salvo["postos"]), [1001])
        self.assertTrue(self.backup.exists())
        self.assertTrue(self.relatorio.exists())
        self.assertEqual(self.db.salvo["ofertas"][1001]["disponivel_manual"], 1)

    def test_colisao_com_id_do_seed_nao_altera_outro_posto(self):
        self.db.salvo["postos"][56] = dict(id=56, mapbox_id="osm:node:123", nome="Posto preservado")
        self.db.begin()
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.assertEqual(self.db.salvo["postos"][56]["nome"], "Posto preservado")

    def test_reexecucao_com_nova_previa_nao_duplica(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.plano = self.root / "plano2.json"
        self.backup, self.relatorio = self.root / "antes2.json", self.root / "depois2.json"
        self.previa()
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 0)
        self.assertEqual(r["postos_inseridos"], 0)
        self.assertEqual(r["ofertas_inseridas"], 0)
        self.assertEqual(len(self.db.salvo["postos"]), 1)

    def test_previa_reconstruida_preserva_coordenadas_float_do_driver(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        for campo in ("latitude", "longitude"):
            self.db.salvo["postos"][1001][campo] = float(self.db.salvo["postos"][1001][campo])
        self.db.begin()
        self.plano = self.root / "plano2.json"
        self.backup, self.relatorio = self.root / "antes2.json", self.root / "depois2.json"
        self.previa()
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 0)
        self.assertEqual(r["postos_inseridos"], 0)
        self.assertEqual(len(self.db.salvo["postos"]), 1)

    def test_disponibilidade_negativa_existente_e_preservada(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.db.salvo["ofertas"][1001]["disponivel_manual"] = 0
        self.db.begin()
        self.plano = self.root / "plano2.json"
        self.backup, self.relatorio = self.root / "antes2.json", self.root / "depois2.json"
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.assertEqual(self.db.salvo["ofertas"][1001]["disponivel_manual"], 0)

    def test_estacao_existente_divergente_recusa_sobrescrita(self):
        self.previa()
        self.assertEqual(self.executar(True)[0], 0)
        self.db.salvo["postos"][1001]["nome"] = "Nome divergente"
        self.db.begin()
        self.plano = self.root / "nova.json"
        self.assertEqual(self.executar()[0], 2)
        self.assertFalse(self.plano.exists())

    def test_mudanca_de_fonte_entre_previa_e_aplicacao_recusa(self):
        self.previa()
        self.dados[0]["nome"] = "Outro nome"
        self.atualizar_fonte()
        self.assertEqual(self.executar(True)[0], 2)
        self.assertEqual(self.db.commits, 0)

    def test_rehash_de_plano_alterado_nao_substitui_reconstrucao(self):
        self.previa()
        p = json.loads(self.plano.read_text(encoding="utf-8"))
        p["plano"]["itens"][0]["dados"]["nome"] = "Fraude sintética"
        self.plano.write_text(json.dumps(p), encoding="utf-8")
        self.assertEqual(self.executar(True)[0], 2)

    def test_falha_no_segundo_insert_reverte_primeiro(self):
        self.dados.append({**self.dados[0], "mapbox_id": "manual:eletroposto:segundo"})
        self.atualizar_fonte()
        self.previa()
        self.db.falhar_insert = True
        self.assertEqual(self.executar(True)[0], 2)
        self.assertEqual(self.db.salvo["postos"], {})
        self.assertEqual(self.db.trabalho["postos"], {})
        self.assertEqual(self.db.commits, 0)

    def test_commit_incerto_nao_alega_reversao(self):
        self.previa()
        self.db.commit_incerto = True
        codigo, r = self.executar(True)
        self.assertEqual(codigo, 2)
        self.assertEqual(r["status"], "resultado_incerto")
        self.assertEqual(len(self.db.salvo["postos"]), 1)
        self.assertNotIn("ROLLBACK", json.dumps(r))

    def test_falha_de_relatorio_apos_commit_preserva_confirmacao(self):
        self.previa()
        real = cli.salvar
        def salvar(caminho, valor):
            if caminho == self.relatorio:
                raise OSError("detalhe-privado")
            return real(caminho, valor)
        with patch.object(cli, "salvar", side_effect=salvar):
            codigo, r = self.executar(True)
        self.assertEqual(codigo, 2)
        self.assertTrue(r["commit_confirmado"])
        self.assertEqual(r["status"], "aplicado_relatorio_pendente")
        self.assertNotIn("detalhe-privado", json.dumps(r))

    def test_backup_existente_bloqueia_antes_da_conexao(self):
        self.previa()
        self.abrir.reset_mock()
        self.backup.write_text("preservar")
        self.assertEqual(self.executar(True)[0], 2)
        self.abrir.assert_not_called()
        self.assertEqual(self.backup.read_text(), "preservar")

    def test_previa_expirada_recusada(self):
        self.previa()
        p = json.loads(self.plano.read_text(encoding="utf-8"))
        p["gerado_em_utc"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        self.plano.write_text(json.dumps(p), encoding="utf-8")
        self.abrir.reset_mock()
        self.assertEqual(self.executar(True)[0], 2)
        self.abrir.assert_not_called()

    def test_destino_engine_indice_unidade_e_conta_conferidos(self):
        for campo, valor in (("banco", "outro"), ("versao", "MySQL"), ("engine", "MyISAM"),
                             ("unico", False), ("unidade", "L"), ("verificado", 0)):
            with self.subTest(campo=campo):
                db = Banco()
                setattr(db, campo, valor)
                self.abrir.return_value = (db, "servidor-sintetico")
                self.assertEqual(self.executar()[0], 2)
                self.assertEqual(db.commits, 0)

    def test_dados_invalidos_recusados_antes_da_conexao(self):
        original = copy.deepcopy(self.dados)
        for campo, valor in (("latitude", True), ("longitude", -999), ("uf", "PE"), ("tipo_posto", "Convencional")):
            with self.subTest(campo=campo):
                self.dados = copy.deepcopy(original)
                self.dados[0][campo] = valor
                self.atualizar_fonte()
                self.abrir.reset_mock()
                self.assertEqual(self.executar()[0], 2)
                self.abrir.assert_not_called()

    def test_hash_errado_e_caminhos_repetidos_recusados(self):
        self.previa()
        self.assertEqual(self.executar(True, ["--sha256", "0" * 64])[0], 2)
        self.backup = self.fonte
        self.assertEqual(self.executar(True)[0], 2)

    def test_identificadores_duplicados_e_json_nan_recusados(self):
        self.dados *= 2
        self.atualizar_fonte()
        self.assertEqual(self.executar()[0], 2)
        self.fonte.write_text('[{"latitude": NaN}]')
        self.assertEqual(self.executar()[0], 2)

    def test_legados_recusam_apply_e_sql_legado_nao_grava(self):
        for modulo in (importar_diesel_medio_seed, importar_eletropostos_seed):
            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                codigo = modulo.main(["--apply"])
            self.assertEqual(codigo, 2)
            self.assertFalse(json.loads(saida.getvalue())["gravacao_habilitada"])
        for nome in ("seed_diesel_medio_joao_pessoa.sql", "seed_eletropostos_joao_pessoa.sql"):
            linhas = (ROOT / "scripts" / nome).read_text().splitlines()
            self.assertTrue(all(not l.strip() or l.lstrip().startswith("--") for l in linhas))

    def test_abrir_recusa_conta_fora_da_lista_antes_da_conexao(self):
        self.patch_abrir.stop()
        config = SimpleNamespace(database="ensaio", host="host-sintetico", port=4000)
        with patch.object(cli, "load_config", return_value=config), patch.dict(os.environ, {"ADMIN_USUARIO_IDS": "9"}), patch.object(cli, "get_db_connection") as conectar:
            with self.assertRaises(cli.RecusaImportacao):
                cli.abrir("ensaio", 7, True)
            conectar.assert_not_called()


if __name__ == "__main__":
    unittest.main()

```

## back_end/tests/test_infra_banco.py

```python
"""Testes simulados: nenhuma dependencia de banco ou de rede."""
from __future__ import annotations

import ast
import contextlib
import copy
import io
import ssl
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch
from typing import Any
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services import database, migrations
from services.admin_reports import emit_report
from scripts import migrar_banco, previa_limpeza_precos


class FakeDB:
    """Modelo de metadados e historico; nao pretende validar sintaxe do servidor."""
    def __init__(self):
        self.tables = {t: "InnoDB" for t in migrations.TABLES[:4]}
        self.columns, self.indexes, self.fks = {}, [], []
        self.ledger, self.fuels, self.log = {}, {}, []
        self.fail_on: str | None = None
        self.commits = self.rollbacks = 0
        self.closed = False
        self.version = "8.0.36"
        self.check_enabled = "ON"
        for t in ("postos", "usuarios"):
            self.column(t, "id", "int", False)

    def column(self, table, field, kind, nullable, collation=None):
        self.columns[(table, field)] = {"tabela": table, "coluna": field, "tipo": kind,
                                      "nulo": "YES" if nullable else "NO", "collation": collation}

    def index(self, table, name, fields, unique=False):
        for i, field in enumerate(fields, 1):
            self.indexes.append({"tabela": table, "indice": name, "coluna": field,
                                 "ordem": i, "nao_unico": 0 if unique else 1})

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class FakeCursor:
    def __init__(self, db):
        self.db, self.rows = db, []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def fetchall(self):
        return copy.deepcopy(self.rows)

    def fetchone(self):
        return copy.deepcopy(self.rows[0]) if self.rows else None

    def execute(self, sql, params=()):
        n = " ".join(sql.replace("`", "").split())
        d = self.db
        d.log.append((n, params))
        if d.fail_on and d.fail_on in n:
            raise RuntimeError("falha simulada")
        if n.startswith("SELECT DATABASE() AS banco, VERSION()"):
            self.rows = [{"banco": "ensaio", "versao": d.version, "fk": 1}]
        elif n.startswith("SHOW VARIABLES"):
            self.rows = [{"Variable_name": "tidb_enable_check_constraint", "Value": d.check_enabled}]
        elif "FROM information_schema.TABLES " in n:
            self.rows = [{"tabela": t, "engine": e} for t, e in d.tables.items()]
        elif "FROM information_schema.COLUMNS " in n:
            self.rows = list(d.columns.values())
        elif "FROM information_schema.STATISTICS " in n:
            self.rows = sorted(d.indexes, key=lambda r: (r["tabela"], r["indice"], r["ordem"]))
        elif "FROM information_schema.KEY_COLUMN_USAGE " in n:
            self.rows = d.fks
        elif "FROM information_schema.CHECK_CONSTRAINTS " in n:
            self.rows = [{"nome": "ck_pc_" + field,
                          "clausula": f"(({field} is null) or ({field} in (0,1)))"}
                         for field in ("disponivel_osm", "disponivel_manual")]
        elif n.startswith("SHOW CREATE TABLE postos_combustiveis"):
            self.rows = [{"Table": "postos_combustiveis", "Create Table": "CREATE TABLE t (CHECK (x IN (0,1)))"}]
        elif n.startswith("SELECT codigo,nome,unidade"):
            self.rows = [{"codigo": k, "nome": v[0], "unidade": v[1]} for k, v in d.fuels.items()]
        elif n.startswith("SELECT versao,sha256,estado,ultimo_passo"):
            self.rows = list(d.ledger.values())
        elif n.startswith("CREATE TABLE IF NOT EXISTS schema_migrations"):
            d.tables["schema_migrations"] = "InnoDB"
            for field, kind, nullable in (
                ("versao", "varchar(96)", False), ("sha256", "char(64)", False),
                ("estado", "varchar(16)", False), ("iniciada_em", "datetime", False),
                ("aplicada_em", "datetime", True), ("ultimo_passo", "int unsigned", False),
                ("erro_tipo", "varchar(80)", True),
            ):
                d.column("schema_migrations", field, kind, nullable)
            d.index("schema_migrations", "PRIMARY", ("versao",), True)
        elif n.startswith("INSERT INTO schema_migrations "):
            version, checksum = params
            if version in d.ledger:
                raise RuntimeError("registro ja existe")
            d.ledger[version] = {"versao": version, "sha256": checksum,
                                  "estado": "em_execucao", "ultimo_passo": 0}
        elif n.startswith("UPDATE schema_migrations SET ultimo_passo"):
            step, version = params
            d.ledger[version]["ultimo_passo"] = step
        elif n.startswith("UPDATE schema_migrations SET estado='aplicada'"):
            d.ledger[params[0]]["estado"] = "aplicada"
        elif n.startswith("UPDATE schema_migrations SET estado='falhou'"):
            d.ledger[params[1]]["estado"] = "falhou"
        elif n.startswith("CREATE TABLE combustiveis "):
            d.tables["combustiveis"] = "InnoDB"
            for field, kind in (("codigo", "varchar(32)"), ("nome", "varchar(50)"), ("unidade", "varchar(8)")):
                d.column("combustiveis", field, kind, False, "ascii_bin" if field == "codigo" else "utf8mb4_unicode_ci")
            d.index("combustiveis", "PRIMARY", ("codigo",), True)
        elif n.startswith("INSERT INTO combustiveis "):
            values = sql.split("VALUES", 1)[1].strip()
            d.fuels = {code: (name, unit) for code, name, unit in ast.literal_eval("[" + values + "]")}
        elif n.startswith("CREATE TABLE postos_combustiveis "):
            table = "postos_combustiveis"
            d.tables[table] = "InnoDB"
            fields = {"posto_id": ("int", False), "combustivel_codigo": ("varchar(32)", False),
                      "disponivel_osm": ("tinyint", True), "osm_verificado_em": ("datetime", True),
                      "disponivel_manual": ("tinyint", True), "manual_atualizado_em": ("datetime", True),
                      "manual_atualizado_por": ("int", True)}
            for field, (kind, nullable) in fields.items():
                d.column(table, field, kind, nullable, "ascii_bin" if field == "combustivel_codigo" else None)
            d.index(table, "PRIMARY", ("posto_id", "combustivel_codigo"), True)
            d.index(table, "idx_pc_combustivel", ("combustivel_codigo",))
            d.index(table, "idx_pc_responsavel", ("manual_atualizado_por",))
            d.fks = [{"coluna": a, "tabela_referenciada": b, "coluna_referenciada": c,
                      "exclusao": "RESTRICT", "atualizacao": "RESTRICT"}
                     for a, b, c in (("posto_id", "postos", "id"),
                                     ("combustivel_codigo", "combustiveis", "codigo"),
                                     ("manual_atualizado_por", "usuarios", "id"))]
        elif n.startswith("ALTER TABLE postos ADD COLUMN"):
            d.column("postos", "marca", "varchar(120)", True)
            d.column("postos", "marca_origem", "enum('osm','manual')", True)
        elif n.startswith("ALTER TABLE postos ADD KEY"):
            d.index("postos", "idx_postos_marca", ("marca",))
        else:
            raise AssertionError("SQL nao previsto pelo simulador: " + n)


class ConfigurationTests(unittest.TestCase):
    def test_url_precedence_and_encoded_password(self):
        config = database.config_from_mapping({"DATABASE_URL": "mysql://u:p%40ss%3A%23@host:4000/teste",
                                               "DB_HOST": "ignorado"})
        self.assertEqual((config.port, config.password, config.database), (4000, "p@ss:#", "teste"))
        self.assertNotIn(config.password, repr(config))

    def test_legacy_requires_explicit_parameters(self):
        with self.assertRaises(database.DatabaseConfigError):
            database.config_from_mapping({"DB_HOST": "host", "DB_PASSWORD": "senha"})
        config = database.config_from_mapping(dict(DB_HOST="host", DB_PORT="26841", DB_USER="avnadmin",
                                                   DB_PASSWORD="senha", DB_NAME="defaultdb"))
        self.assertEqual(config.port, 26841)

    def test_invalid_url_and_tls_downgrade(self):
        for url in ("postgres://u:p@host/db", "mysql://u:p@host:0/db", "mysql://u:p@host/",
                    "mysql://u:p@host/db?ssl=false", "mysql://u:p@host/db#segredo"):
            with self.subTest(url=url), self.assertRaises(database.DatabaseConfigError) as error:
                database.config_from_mapping({"DATABASE_URL": url})
            self.assertNotIn(url, str(error.exception))

    def test_tls_verification_and_readonly_transaction(self):
        config = database.DatabaseConfig("host", 4000, "u", "senha", "teste")
        conn = MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        driver = types.ModuleType("pymysql")
        cursors = types.ModuleType("pymysql.cursors")
        driver: Any = types.ModuleType("pymysql")
        cursors: Any = types.ModuleType("pymysql.cursors")
        cursors.DictCursor = object
        driver.cursors, driver.connect = cursors, Mock(return_value=conn)
        with patch.dict(sys.modules, {"pymysql": driver, "pymysql.cursors": cursors}):
            self.assertIs(database.get_db_connection(read_only=True, time_zone="+00:00", config=config), conn)
        kwargs = driver.connect.call_args.kwargs
        self.assertEqual(kwargs["ssl"].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(kwargs["ssl"].check_hostname)
        self.assertFalse(kwargs["autocommit"])
        self.assertIn("READ ONLY", cursor.execute.call_args_list[-1].args[0])

    def test_connection_closed_if_session_setup_fails(self):
        config = database.DatabaseConfig("host", 4000, "u", "p", "teste")
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value.execute.side_effect = RuntimeError
        driver: Any = types.ModuleType("pymysql")
        cursors: Any = types.ModuleType("pymysql.cursors")
        cursors.DictCursor = object
        driver.cursors, driver.connect = cursors, Mock(return_value=conn)
        with patch.dict(sys.modules, {"pymysql": driver, "pymysql.cursors": cursors}), self.assertRaises(RuntimeError):
            database.get_db_connection(config=config)
        conn.close.assert_called_once()


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        # FakeDB modela somente o catálogo 001/002. O schema completo é
        # verificado em MySQL por integracao_participacao.py.
        self.migrations = migrations.load_migrations(ROOT / "migrations")[:2]

    def test_split_sql_respects_quotes_comments_and_semicolons(self):
        self.assertEqual(migrations.split_sql("-- x\nINSERT INTO t VALUES ('a;b'); /* ; */ SELECT `a;b`;"),
                         ["INSERT INTO t VALUES ('a;b')", "SELECT `a;b`"])
        for text in ("SELECT 'ab", "/* incompleto", "/*! DROP TABLE t */"):
            with self.assertRaises(migrations.MigrationError):
                migrations.split_sql(text)

    def test_dry_run_never_creates_control_or_changes_data(self):
        report = migrations.run(self.db, self.migrations)
        self.assertEqual([m["estado"] for m in report["migracoes"]], ["pendente", "pendente"])
        self.assertTrue(all(sql.startswith(("SELECT", "SHOW")) for sql, _ in self.db.log))
        self.assertEqual(self.db.commits, 0)
        self.assertNotIn("schema_migrations", self.db.tables)

    def test_apply_and_repeat_without_rerunning_ddl(self):
        report = migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        self.assertEqual(len(report["aplicadas_nesta_execucao"]), 2)
        self.assertEqual(self.db.fuels, migrations.FUELS)
        self.db.log.clear()
        again = migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        self.assertEqual(again["aplicadas_nesta_execucao"], [])
        self.assertTrue(all(sql.startswith(("SELECT", "SHOW")) for sql, _ in self.db.log))

    def test_wrong_target_blocks_before_any_ddl(self):
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations, apply=True, expected_database="outro")
        self.assertFalse(any(sql.startswith("CREATE") for sql, _ in self.db.log))

    def test_partial_ddl_failure_is_recorded_and_never_auto_resumed(self):
        self.db.fail_on = "CREATE TABLE postos_combustiveis"
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        first = self.migrations[0]["versao"]
        self.assertEqual(self.db.ledger[first]["estado"], "falhou")
        self.assertIn("combustiveis", self.db.tables)
        self.db.fail_on = None
        self.db.log.clear()
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        self.assertTrue(all(sql.startswith(("SELECT", "SHOW")) for sql, _ in self.db.log))

    def test_checksum_change_blocks_applied_migration(self):
        migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        changed = copy.deepcopy(self.migrations)
        changed[0]["sha256"] = "0" * 64
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, changed)

    def test_untracked_existing_structure_is_not_silently_adopted(self):
        self.db.tables["combustiveis"] = "InnoDB"
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations)

    def test_running_migration_is_not_overwritten(self):
        with self.db.cursor() as cursor:
            cursor.execute(migrations.LEDGER_DDL)
        item = self.migrations[0]
        self.db.ledger[item["versao"]] = {"versao": item["versao"], "sha256": item["sha256"],
                                           "estado": "em_execucao", "ultimo_passo": 0}
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        self.assertEqual(self.db.ledger[item["versao"]]["estado"], "em_execucao")

    def test_competing_claim_does_not_change_another_execution(self):
        with self.db.cursor() as cursor:
            cursor.execute(migrations.LEDGER_DDL)
        item = self.migrations[0]
        self.db.ledger[item["versao"]] = {"versao": item["versao"], "sha256": item["sha256"],
                                           "estado": "em_execucao", "ultimo_passo": 0}
        self.db.log.clear()
        with self.assertRaises(migrations.MigrationError):
            migrations.apply_one(self.db, item)
        self.assertEqual(self.db.ledger[item["versao"]]["estado"], "em_execucao")
        self.assertFalse(any(sql.startswith(("CREATE", "ALTER", "UPDATE")) for sql, _ in self.db.log))

    def test_schema_drift_blocks_even_with_matching_checksum(self):
        migrations.run(self.db, self.migrations, apply=True, expected_database="ensaio")
        self.db.fks[0]["exclusao"] = "CASCADE"
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations)

    def test_check_disabled_or_old_mysql_blocked(self):
        self.db.version = "5.7.25-TiDB-v8.5.0"
        self.db.check_enabled = "OFF"
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations)
        self.db.version = "5.7.44"
        with self.assertRaises(migrations.MigrationError):
            migrations.run(self.db, self.migrations)

    def test_damaged_sql_is_rejected_before_database_access(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in migrations.FILES:
                (Path(folder) / name).write_text("DROP TABLE usuarios;", encoding="utf-8")
            with self.assertRaises(migrations.MigrationError):
                migrations.load_migrations(Path(folder))


class PreviewTests(unittest.TestCase):
    def fake_connection(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [{"banco": "ensaio"}, {"quantidade": 15}]
        cursor.fetchall.side_effect = [
            [{"id": 10, "posto_id": 1, "usuario_id": 7, "preco": "6.20"}],
            [{"id": 1, "registo_id": 10}, {"id": 2, "registo_id": 999}],
            [{"id": 7, "karma": 5}, {"id": 8, "karma": 0}, {"id": 9, "karma": None}],
        ]
        return conn, cursor

    def test_preview_lists_votes_and_all_users_without_writes(self):
        conn, cursor = self.fake_connection()
        result = previa_limpeza_precos.build_preview(conn)
        self.assertFalse(result["gravacoes_no_banco"])
        self.assertEqual(result["resumo"]["votos_associados"], 1)
        self.assertEqual(result["resumo"]["votos_sem_preco_correspondente"], 1)
        self.assertEqual(len(result["karma_previsto"]), 3)
        self.assertTrue(all(c.args[0].lstrip().startswith("SELECT") for c in cursor.execute.call_args_list))
        conn.commit.assert_not_called()

    def test_preview_rejects_apply_flag_before_opening_connection(self):
        with patch.object(previa_limpeza_precos, "get_db_connection") as connect:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                previa_limpeza_precos.main(["--aplicar"])
        self.assertEqual(error.exception.code, 2)
        connect.assert_not_called()

    def test_cli_requests_readonly_and_omits_connection_secrets(self):
        with patch.object(previa_limpeza_precos, "get_db_connection", side_effect=RuntimeError("senha_exposta")) as connect:
            with patch.object(previa_limpeza_precos, "emit_report") as emit:
                self.assertEqual(previa_limpeza_precos.main([]), 1)
        self.assertTrue(connect.call_args.kwargs["read_only"])
        self.assertNotIn("senha_exposta", str(emit.call_args))

    def test_migration_default_cli_is_readonly(self):
        db = FakeDB()
        with patch.object(migrar_banco, "get_db_connection", return_value=db) as connect:
            with patch.object(migrar_banco, "emit_report"):
                self.assertEqual(migrar_banco.main([]), 0)
        self.assertTrue(connect.call_args.kwargs["read_only"])
        self.assertTrue(db.closed)

    def test_migration_apply_requires_explicit_database(self):
        with patch.object(migrar_banco, "get_db_connection") as connect:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                migrar_banco.main(["--aplicar"])
        self.assertEqual(error.exception.code, 2)
        connect.assert_not_called()

    def test_report_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "relatorio.json"
            with contextlib.redirect_stdout(io.StringIO()):
                emit_report({"versao": 1}, str(path))
            with self.assertRaises(FileExistsError):
                emit_report({"versao": 2}, str(path))
            self.assertIn('"versao": 1', path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

```

## back_end/tests/test_osm_bbox_consulta_unica.py

```python
"""Execução real do CLI bbox; fonte simulada, sem rede e sem banco."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import importar_postos_osm as cli


class ConsultaBboxTests(unittest.TestCase):
    def rodar(self):
        with contextlib.redirect_stdout(io.StringIO()), patch.object(
            cli.osm, "area_configurada", return_value=(-7.30, -35.05, -6.95, -34.75),
        ):
            return cli.main(["--buscar", "--bbox=-7.15,-34.9,-7.1,-34.85", "--somente-fonte"],
                            get_conn=lambda: self.fail("Banco proibido."))

    def test_primeira_resposta_nao_e_descartada_por_segunda_chamada(self):
        sucesso = ({"elements": []}, {"tentativas": 1})
        falha = cli.osm.OSMIndisponivel("Não deveria consultar outra vez.")
        with patch.object(cli.osm, "consultar_com_contingencia", side_effect=[sucesso, falha]) as consulta:
            self.assertEqual(self.rodar(), 0)
        consulta.assert_called_once()

    def test_falha_da_fonte_nao_provoca_segunda_consulta_no_cli(self):
        with patch.object(cli.osm, "consultar_com_contingencia", side_effect=cli.osm.OSMIndisponivel("Falha sintética.")) as consulta:
            self.assertEqual(self.rodar(), 2)
        consulta.assert_called_once()


if __name__ == "__main__":
    unittest.main()

```