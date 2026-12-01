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

from pymysql.err import MySQLError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.database import get_db_connection, load_config
from services.servicos_postos import administradores

COLUNAS = (
    "mapbox_id", "nome", "endereco", "bairro", "cidade", "uf", "latitude",
    "longitude", "horario_funcionamento", "tipo_posto", "marca", "marca_origem",
)

HORARIOS_ABREVIADOS = {
    "Segunda a sábado das 10h às 22h; domingo das 11h30 às 22h":
        "Seg a sáb 10h-22h; dom 11h30-22h",
    "Segunda a sábado das 10h às 22h; domingo das 12h às 22h":
        "Seg a sáb 10h-22h; dom 12h-22h",
}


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
    return json.loads(
        bruto.decode("utf-8-sig"),
        parse_float=Decimal,
        parse_constant=recusar_numero,
        object_pairs_hook=sem_repetidas,
    ), bruto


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
        return {
            chave: normalizar_json(item)
            for chave, item in valor.items()
        }
    if isinstance(valor, (list, tuple)):
        return [normalizar_json(item) for item in valor]
    return valor


def canonico(valor):
    return json.dumps(
        normalizar_json(valor),
        ensure_ascii=False,
        sort_keys=True,
        default=serializar,
        allow_nan=False,
    )


def salvar(caminho, valor):
    conteudo = canonico(valor) + "\n"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("x", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(conteudo)
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def texto(valor, limite, opcional=False):
    if opcional and valor is None:
        return None
    if (
        not isinstance(valor, str)
        or not valor.strip()
        or len(valor.strip()) > limite
    ):
        raise RecusaImportacao(
            "Campo textual ausente ou fora do limite."
        )
    if any(ord(c) < 32 or ord(c) == 127 for c in valor):
        raise RecusaImportacao(
            "Texto contém caracteres de controle."
        )
    return valor.strip()


def coordenada(valor, limite):
    if isinstance(valor, bool) or not isinstance(valor, (int, Decimal)):
        raise RecusaImportacao("Coordenada deve ser numérica.")
    numero = Decimal(valor)
    if not numero.is_finite() or not -limite <= numero <= limite:
        raise RecusaImportacao("Coordenada inválida.")
    return str(numero.quantize(Decimal("0.000001")))


def horario_para_banco(original):
    """Abrevia apenas os dois textos aprovados; recusa outros acima de 50."""
    if original is None:
        return None
    valor = (
        HORARIOS_ABREVIADOS.get(original, original)
        if isinstance(original, str)
        else original
    )
    if isinstance(valor, str) and len(valor.strip()) > 50:
        raise RecusaImportacao(
            "horario_funcionamento excede 50 caracteres; revisão explícita necessária."
        )
    return texto(valor, 50)


def carregar_fonte(caminho):
    dados, bruto = ler_json(caminho)
    if not isinstance(dados, list) or not 1 <= len(dados) <= 100:
        raise RecusaImportacao(
            "Esperada lista de 1 a 100 eletropostos."
        )

    itens: list[dict[str, Any]] = []
    chaves = set()

    for linha in dados:
        if not isinstance(linha, dict):
            raise RecusaImportacao("Estação inválida.")

        chave = texto(linha.get("mapbox_id"), 100)
        if (
            not re.fullmatch(
                r"manual:eletroposto:[a-z0-9_-]+",
                chave or "",
            )
            or chave in chaves
        ):
            raise RecusaImportacao(
                "Identificador externo inválido ou duplicado."
            )

        oferta = linha.get("oferta")
        if (
            not isinstance(oferta, dict)
            or oferta.get("combustivel_codigo") != "recarga_eletrica"
        ):
            raise RecusaImportacao(
                "Produto deve ser recarga elétrica."
            )

        if (
            type(oferta.get("disponivel_manual")) is not int
            or oferta["disponivel_manual"] != 1
        ):
            raise RecusaImportacao(
                "Este conjunto exige oferta manual validada positiva."
            )

        if (
            oferta.get("disponivel_osm") is not None
            or linha.get("tipo_posto") != "Eletroposto"
        ):
            raise RecusaImportacao(
                "Origem ou tipo de estação incompatível."
            )

        cidade = texto(linha.get("cidade"), 100)
        normal = (
            unicodedata.normalize("NFKD", cidade or "")
            .encode("ascii", "ignore")
            .decode()
            .upper()
        )
        if normal != "JOAO PESSOA" or linha.get("uf") != "PB":
            raise RecusaImportacao(
                "Conjunto limitado a João Pessoa/PB."
            )

        horario_original = (
            linha["horario"]
            if "horario" in linha
            else linha.get("horario_funcionamento")
        )
        posto = dict(
            mapbox_id=chave,
            nome=texto(linha.get("nome"), 100),
            endereco=texto(linha.get("endereco"), 255),
            bairro=texto(linha.get("bairro"), 100, True),
            cidade=cidade,
            uf="PB",
            latitude=coordenada(linha.get("latitude"), 90),
            longitude=coordenada(linha.get("longitude"), 180),
            horario_funcionamento=horario_para_banco(horario_original),
            tipo_posto="Eletroposto",
            marca=texto(linha.get("marca"), 120, True),
            marca_origem="manual",
        )

        referencia = linha.get("referencia_kwh")
        if referencia is not None:
            if type(referencia) not in (int, Decimal):
                raise RecusaImportacao(
                    "Referência monetária inválida."
                )
            referencia = Decimal(referencia)
            if not referencia.is_finite() or not 0 < referencia <= 25:
                raise RecusaImportacao(
                    "Referência monetária fora do limite."
                )

        itens.append(
            dict(
                posto=posto,
                horario_fonte_original=horario_original,
                referencia_nao_aplicada=referencia,
            )
        )
        chaves.add(chave)

    return itens, hashlib.sha256(bruto).hexdigest()


def abrir(banco, admin_id, leitura):
    config = load_config()

    if config.database != banco or admin_id not in administradores():
        raise RecusaImportacao(
            "Confira banco esperado e ADMIN_USUARIO_IDS do servidor."
        )

    identidade = hashlib.sha256(
        canonico(
            [
                config.host,
                config.port,
                config.user,
                config.database,
            ]
        ).encode()
    ).hexdigest()

    conn = get_db_connection(
        config=config,
        read_only=leitura,
        time_zone="+00:00",
    )
    return conn, identidade


def construir_plano(
    conn,
    itens,
    fonte_sha,
    identidade,
    banco,
    admin_id,
    aplicar,
) -> dict[str, Any]:
    with conn.cursor() as c:
        c.execute(
            "SELECT DATABASE() AS banco, VERSION() AS versao"
        )
        destino = c.fetchone()

        if (
            not destino
            or destino["banco"] != banco
            or "tidb" not in destino["versao"].lower()
        ):
            raise RecusaImportacao(
                "Destino incompatível com o TiDB esperado."
            )

        c.execute(
            "SELECT TABLE_NAME,ENGINE "
            "FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA=DATABASE() "
            "AND TABLE_NAME IN "
            "('postos','postos_combustiveis','usuarios')"
        )

        engines = {
            linha["TABLE_NAME"]: linha["ENGINE"]
            for linha in c.fetchall()
        }

        if any(
            str(engines.get(tabela, "")).lower() != "innodb"
            for tabela in (
                "postos",
                "postos_combustiveis",
                "usuarios",
            )
        ):
            raise RecusaImportacao(
                "Tabelas transacionais não confirmadas."
            )

        c.execute(
            "SELECT INDEX_NAME,NON_UNIQUE,COLUMN_NAME,SEQ_IN_INDEX "
            "FROM information_schema.STATISTICS "
            "WHERE TABLE_SCHEMA=DATABASE() "
            "AND TABLE_NAME='postos' "
            "ORDER BY INDEX_NAME,SEQ_IN_INDEX"
        )

        indices: dict[str, list[dict[str, Any]]] = {}

        for linha in c.fetchall():
            indices.setdefault(
                linha["INDEX_NAME"],
                [],
            ).append(linha)

        # Esta verificação fica FORA do for.
        # Uma lista vazia também precisa ser recusada.
        tem_indice_unico = any(
            len(colunas) == 1
            and str(colunas[0]["NON_UNIQUE"]).strip() == "0"
            and colunas[0]["COLUMN_NAME"] == "mapbox_id"
            for colunas in indices.values()
        )

        if not tem_indice_unico:
            raise RecusaImportacao(
                "Índice único de identificador externo ausente."
            )

        c.execute(
            "SELECT unidade FROM combustiveis "
            "WHERE codigo='recarga_eletrica'"
        )
        produto = c.fetchone()

        if not produto or produto["unidade"] != "kWh":
            raise RecusaImportacao(
                "Produto/unidade kWh não confirmado."
            )

        lock = " FOR UPDATE" if aplicar else ""

        c.execute(
            "SELECT id,email_verificado "
            "FROM usuarios WHERE id=%s" + lock,
            (admin_id,),
        )
        usuario = c.fetchone()

        if not usuario or usuario["email_verificado"] != 1:
            raise RecusaImportacao(
                "Conta administrativa verificada não encontrada."
            )

        decisoes: list[dict[str, Any]] = []

        for item in itens:
            esperado = item["posto"]

            c.execute(
                "SELECT id,"
                + ",".join(COLUNAS)
                + " FROM postos WHERE mapbox_id=%s"
                + lock,
                (esperado["mapbox_id"],),
            )

            linhas_postos = c.fetchall()

            if len(linhas_postos) > 1:
                raise RecusaImportacao(
                    "Identificador externo duplicado no banco."
                )

            atual = linhas_postos[0] if linhas_postos else None
            oferta = None

            if atual is not None:
                comparavel = {
                    campo: atual[campo]
                    for campo in COLUNAS
                }

                for campo in ("latitude", "longitude"):
                    comparavel[campo] = str(
                        Decimal(str(comparavel[campo])).quantize(
                            Decimal("0.000001")
                        )
                    )

                if comparavel != esperado:
                    raise RecusaImportacao(
                        "Estação existente diverge; "
                        "revisão individual necessária."
                    )

                c.execute(
                    "SELECT posto_id,combustivel_codigo,"
                    "disponivel_osm,disponivel_manual,"
                    "manual_atualizado_em,manual_atualizado_por "
                    "FROM postos_combustiveis "
                    "WHERE posto_id=%s "
                    "AND combustivel_codigo='recarga_eletrica'"
                    + lock,
                    (atual["id"],),
                )
                oferta = c.fetchone()

            decisoes.append(
                dict(
                    dados=esperado,
                    horario_fonte_original=item["horario_fonte_original"],
                    estado_posto=atual,
                    estado_oferta=oferta,
                    inserir_posto=atual is None,
                    inserir_oferta=oferta is None,
                    referencia_nao_aplicada=(
                        item["referencia_nao_aplicada"]
                    ),
                )
            )

    return dict(
        versao=2,
        fonte_sha256=fonte_sha,
        servidor_sha256=identidade,
        banco=banco,
        admin_id=admin_id,
        itens=decisoes,
    )


def gravar(conn, plano):
    mapeamento = []

    with conn.cursor() as c:
        for item in plano["itens"]:
            dados = item["dados"]

            if item["inserir_posto"]:
                c.execute(
                    "INSERT INTO postos ("
                    + ",".join(COLUNAS)
                    + ") VALUES ("
                    + ",".join(["%s"] * len(COLUNAS))
                    + ")",
                    tuple(dados[k] for k in COLUNAS),
                )
                posto_id = c.lastrowid
                if type(posto_id) is not int or posto_id <= 0:
                    raise RecusaImportacao(
                        "ID gerado não confirmado."
                    )
            else:
                posto_id = item["estado_posto"]["id"]

            if item["inserir_oferta"]:
                c.execute(
                    "INSERT INTO postos_combustiveis "
                    "(posto_id,combustivel_codigo,disponivel_manual,"
                    "manual_atualizado_por,manual_atualizado_em) "
                    "VALUES "
                    "(%s,'recarga_eletrica',1,%s,UTC_TIMESTAMP())",
                    (posto_id, plano["admin_id"]),
                )

            mapeamento.append(
                dict(
                    id=posto_id,
                    mapbox_id=dados["mapbox_id"],
                )
            )

    return mapeamento


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--arquivo",
        type=Path,
        default=ROOT / "scripts/eletropostos_joao_pessoa_seed.json",
    )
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
            raise RecusaImportacao(
                "Informe banco e conta válidos."
            )

        itens, fonte_sha = carregar_fonte(args.arquivo)
        esperado = None

        if args.aplicar:
            if (
                not args.backup
                or not args.relatorio
                or not args.sha256
            ):
                raise RecusaImportacao(
                    "Aplicação exige hash da prévia, "
                    "backup e relatório novos."
                )

            esperado, bruto = ler_json(args.plano)
            if (
                hashlib.sha256(bruto).hexdigest()
                != args.sha256.lower()
            ):
                raise RecusaImportacao(
                    "Hash da prévia diverge."
                )

            instante = datetime.fromisoformat(
                esperado["gerado_em_utc"]
            )
            agora = datetime.now(timezone.utc)
            if (
                instante.tzinfo is None
                or not (
                    agora - timedelta(hours=24)
                    <= instante
                    <= agora + timedelta(minutes=5)
                )
            ):
                raise RecusaImportacao(
                    "Prévia expirada ou com data inválida."
                )

            destinos = [args.backup, args.relatorio]
        else:
            destinos = [args.plano]

        caminhos = destinos + [args.arquivo, args.plano]
        quantidade_esperada = len(destinos) + (
            2 if args.aplicar else 1
        )
        if (
            len({p.resolve() for p in caminhos})
            != quantidade_esperada
        ):
            raise RecusaImportacao(
                "Caminhos de entrada/saída devem ser distintos."
            )

        if any(
            p.exists() or p.suffix.lower() != ".json"
            for p in destinos
        ):
            raise RecusaImportacao(
                "Escolha arquivos JSON novos."
            )

        etapa = "conectar_e_conferir"
        conn, identidade = abrir(
            args.banco,
            args.admin_id,
            not args.aplicar,
        )

        if args.aplicar:
            conn.begin()

        plano = construir_plano(
            conn,
            itens,
            fonte_sha,
            identidade,
            args.banco,
            args.admin_id,
            args.aplicar,
        )

        if args.aplicar:
            if (
                esperado is None
                or canonico(plano) != canonico(esperado["plano"])
            ):
                raise RecusaImportacao(
                    "Fonte, destino ou estado mudou; "
                    "gere outra prévia."
                )

            etapa = "salvar_backup"
            salvar(
                args.backup,
                dict(
                    plano=plano,
                    plano_sha256=args.sha256,
                    finalidade="estado_anterior",
                ),
            )

            etapa = "gravar_catalogo"
            mapeamento = gravar(conn, plano)

            etapa = "commit"
            commit_tentado = True
            conn.commit()
            commit_confirmado = True

            etapa = "salvar_relatorio"
            salvar(
                args.relatorio,
                dict(
                    status="aplicado",
                    fonte_sha256=fonte_sha,
                    mapeamento=mapeamento,
                    precos_inseridos=0,
                    karma_adicionado=0,
                    eventos_preco=0,
                ),
            )

            print(
                json.dumps(
                    dict(
                        status="aplicado",
                        postos_inseridos=sum(
                            i["inserir_posto"]
                            for i in plano["itens"]
                        ),
                        ofertas_inseridas=sum(
                            i["inserir_oferta"]
                            for i in plano["itens"]
                        ),
                        precos_inseridos=0,
                    )
                )
            )

        else:
            conn.rollback()
            etapa = "salvar_previa"

            digest = salvar(
                args.plano,
                dict(
                    gerado_em_utc=(
                        datetime.now(timezone.utc).isoformat()
                    ),
                    plano=plano,
                ),
            )

            print(
                json.dumps(
                    dict(
                        status="previa",
                        itens=len(itens),
                        sha256_plano=digest,
                        postos_a_inserir=sum(
                            i["inserir_posto"]
                            for i in plano["itens"]
                        ),
                    )
                )
            )

        return 0

    except Exception as erro:
        status = (
            "aplicado_relatorio_pendente"
            if commit_confirmado
            else (
                "resultado_incerto"
                if commit_tentado
                else "interrompido"
            )
        )

        print(
            json.dumps(
                dict(
                    status=status,
                    etapa=etapa,
                    erro_tipo=type(erro).__name__,
                    codigo_mysql=(
                        erro.args[0]
                        if isinstance(erro, MySQLError)
                        and erro.args
                        and type(erro.args[0]) is int
                        else None
                    ),
                    commit_tentado=commit_tentado,
                    commit_confirmado=commit_confirmado,
                    orientacao=(
                        str(erro)
                        if isinstance(erro, RecusaImportacao)
                        else "Detalhes técnicos omitidos."
                    ),
                    mensagem=(
                        "Confira o estado antes de repetir; "
                        "detalhes técnicos omitidos."
                    ),
                )
            )
        )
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
