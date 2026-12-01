"""Auditoria dos seeds de diesel/recarga. Não aplica nem corrige dados."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LIMITE = 2000
CODIGOS = ("diesel", "recarga_eletrica")


class DestinoDivergente(ValueError):
    pass


class EscopoExcedido(ValueError):
    pass


class ServidorIncompativel(ValueError):
    pass


def objeto_unico(pares):
    obj = {}
    for chave, valor in pares:
        if chave in obj:
            raise ValueError("Chave JSON repetida.")
        obj[chave] = valor
    return obj


def nao_finito(_):
    raise ValueError("Número JSON não finito.")


def carregar(caminho, carga):
    if carga not in CODIGOS:
        raise ValueError("Carga desconhecida.")
    with Path(caminho).open("rb") as arquivo:
        bruto = arquivo.read(2 * 1024 * 1024 + 1)
    if len(bruto) > 2 * 1024 * 1024:
        raise EscopoExcedido("Arquivo excede 2 MB.")
    dados = json.loads(
        bruto.decode("utf-8-sig"), parse_float=Decimal,
        parse_constant=nao_finito, object_pairs_hook=objeto_unico,
    )
    if not isinstance(dados, list) or not 1 <= len(dados) <= 500:
        raise ValueError("Esperada uma lista de 1 a 500 itens.")
    itens, ids, chaves = [], set(), set()
    for linha in dados:
        if not isinstance(linha, dict):
            raise ValueError("Item inválido.")
        if carga == "diesel" and linha.get("combustivel_codigo") != "diesel":
            raise ValueError("Produto incompatível com o arquivo diesel.")
        if carga == "recarga_eletrica" and (
            linha.get("tipo_posto") != "Eletroposto"
            or not isinstance(linha.get("oferta"), dict)
            or linha["oferta"].get("combustivel_codigo") != "recarga_eletrica"
        ):
            raise ValueError("Produto incompatível com o arquivo de eletropostos.")
        ident = linha.get("posto_id" if carga == "diesel" else "id")
        chave = linha.get("mapbox_id")
        if type(ident) is not int or ident <= 0 or ident in ids:
            raise ValueError("ID inválido ou repetido.")
        if not isinstance(chave, str) or not re.fullmatch(
            r"osm:(?:node|way|relation):[1-9][0-9]*|manual:eletroposto:[a-z0-9_-]+", chave,
        ) or chave in chaves:
            raise ValueError("Identificador externo inválido ou repetido.")
        valor = linha.get("valor" if carga == "diesel" else "referencia_kwh")
        if valor is None and carga == "diesel":
            raise ValueError("Referência diesel ausente.")
        if valor is not None:
            if type(valor) not in (int, Decimal):
                raise ValueError("Referência deve ser numérica.")
            valor = Decimal(valor)
            if not valor.is_finite() or not 0 < valor <= 1000:
                raise ValueError("Referência inválida.")
            if valor != valor.quantize(Decimal("0.01")):
                raise ValueError("Referência deve ter até duas casas decimais.")
        ids.add(ident)
        chaves.add(chave)
        itens.append(dict(carga=carga, id_seed=ident, chave=chave, referencia=valor))
    return itens, dict(carga=carga, sha256=hashlib.sha256(bruto).hexdigest(), itens=len(itens))


def ler(cursor, sql, params=()):
    if not sql.lstrip().upper().startswith("SELECT "):
        raise ValueError("A auditoria aceita somente SELECT.")
    cursor.execute(sql, params)
    linhas = cursor.fetchall()
    if len(linhas) > LIMITE:
        raise EscopoExcedido("Consulta excede o limite; relatório não será publicado.")
    return linhas


def auditar(conn, itens, fontes, banco) -> dict[str, Any]:
    if not isinstance(banco, str) or not banco.strip() or not itens:
        raise ValueError("Informe destino e itens esperados.")
    ids = sorted({i["id_seed"] for i in itens})
    chaves = sorted({i["chave"] for i in itens})
    with conn.cursor() as cursor:
        destino = ler(cursor, "SELECT DATABASE() AS banco, VERSION() AS versao, "
                      "@@session.time_zone AS fuso_sessao")
        if len(destino) != 1 or destino[0]["banco"] != banco:
            raise DestinoDivergente("Banco diferente do esperado.")
        if "tidb" not in str(destino[0]["versao"]).lower():
            raise ServidorIncompativel("Esta auditoria espera o TiDB.")
        marcas = ",".join(["%s"] * len(ids))
        externas = ",".join(["%s"] * len(chaves))
        postos = ler(cursor,
            "SELECT id,mapbox_id,nome,tipo_posto,endereco,bairro,cidade,uf,"
            "latitude,longitude,marca FROM postos WHERE id IN (" + marcas + ") "
            "OR mapbox_id IN (" + externas + ") ORDER BY id LIMIT %s",
            (*ids, *chaves, LIMITE + 1))
        consultados = sorted(set(ids) | {p["id"] for p in postos})
        marcas = ",".join(["%s"] * len(consultados))
        precos = ler(cursor,
            "SELECT id,posto_id,usuario_id,tipo_combustivel,preco,data_registro,"
            "confianca_score FROM registos_preco WHERE posto_id IN (" + marcas + ") "
            "ORDER BY id LIMIT %s",
            (*consultados, LIMITE + 1))
        ofertas = ler(cursor,
            "SELECT posto_id,combustivel_codigo,disponivel_osm,disponivel_manual,"
            "manual_atualizado_por,manual_atualizado_em FROM postos_combustiveis "
            "WHERE posto_id IN (" + marcas + ") "
            "ORDER BY posto_id,combustivel_codigo LIMIT %s",
            (*consultados, LIMITE + 1))

    por_id = {p["id"]: p for p in postos}
    vinculos, resolvidos = [], []
    for item in itens:
        pelo_id = por_id.get(item["id_seed"])
        pela_chave = [p for p in postos if p["mapbox_id"] == item["chave"]]
        if len(pela_chave) > 1:
            estado = "chave_duplicada_no_banco"
        elif pelo_id and pelo_id["mapbox_id"] == item["chave"]:
            estado = "id_e_chave_coincidem_atualmente"
        elif pelo_id:
            estado = "id_ocupado_por_outra_chave"
        elif pela_chave:
            estado = "chave_encontrada_em_outro_id"
        else:
            estado = "sem_correspondencia"
        ids_chave = [p["id"] for p in pela_chave]
        vinculos.append(dict(
            carga=item["carga"], id_seed=item["id_seed"], chave_seed=item["chave"],
            chave_atual_no_id=pelo_id["mapbox_id"] if pelo_id else None,
            ids_encontrados_pela_chave=ids_chave, estado=estado,
        ))
        resolvidos.append((item, set(ids_chave) | {item["id_seed"]}))

    candidatos = 0
    for preco in precos:
        codigo = {
            "Diesel": "diesel", "Recarga Elétrica": "recarga_eletrica",
            "Recarga Elétrica (kWh)": "recarga_eletrica",
        }.get(preco["tipo_combustivel"])
        compativeis = [item["chave"] for item, encontrados in resolvidos
            if item["carga"] == codigo and preco["posto_id"] in encontrados
            and item["referencia"] is not None
            and Decimal(str(preco["preco"])) == item["referencia"]]
        preco["referencias_compativeis_por_valor"] = compativeis
        candidatos += bool(compativeis)

    return dict(
        status="ok", modo="auditoria_sem_gravacao",
        capturado_em_utc=datetime.now(timezone.utc).isoformat(),
        destino=destino[0], fontes=fontes,
        resumo=dict(
            itens_seed=len(itens), postos_encontrados=len(postos), precos_listados=len(precos),
            precos_compativeis_por_valor=candidatos, ofertas_listadas=len(ofertas),
            vinculos_por_estado=dict(Counter(v["estado"] for v in vinculos)),
        ),
        limites=[
            "Compatibilidade de ID/valor não comprova origem nem autoriza excluir registros.",
            "Coincidência atual de ID/chave não descarta sobrescrita anterior; comparar backups.",
            "Datas do banco são preservadas sem atribuir fuso ausente ao dado legado.",
            "Hashes identificam os arquivos lidos; não validam dados externos ou tarifas.",
        ],
        vinculos=vinculos, postos=postos, precos=precos, ofertas=ofertas,
    )


def serializar(valor):
    if isinstance(valor, Decimal) and valor.is_finite():
        return str(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    raise TypeError("Valor não serializável.")


def conectar(**kwargs):
    from services.database import get_db_connection
    return get_db_connection(**kwargs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", required=True)
    parser.add_argument("--diesel", type=Path, default=ROOT / "scripts/diesel_medio_joao_pessoa_seed.json")
    parser.add_argument("--eletropostos", type=Path, default=ROOT / "scripts/eletropostos_joao_pessoa_seed.json")
    parser.add_argument("--relatorio", type=Path, required=True)
    args = parser.parse_args(argv)
    etapa = "validar_arquivos"
    try:
        if args.relatorio.exists() or args.relatorio.suffix.lower() != ".json":
            raise ValueError("Use um relatório JSON novo.")
        diesel, fonte_diesel = carregar(args.diesel, "diesel")
        eletricos, fonte_eletricos = carregar(args.eletropostos, "recarga_eletrica")
        etapa = "abrir_conexao_somente_leitura"
        conn = conectar(read_only=True, time_zone="+00:00")
        try:
            etapa = "consultar_destino_e_candidatos"
            resultado = auditar(conn, diesel + eletricos, [fonte_diesel, fonte_eletricos], args.banco)
        finally:
            try:
                conn.rollback()
            finally:
                conn.close()
        etapa = "salvar_relatorio_local"
        texto = json.dumps(resultado, ensure_ascii=False, indent=2, default=serializar, allow_nan=False)
        args.relatorio.parent.mkdir(parents=True, exist_ok=True)
        with args.relatorio.open("x", encoding="utf-8") as arquivo:
            arquivo.write(texto + "\n")
        print(json.dumps(dict(status="ok", modo=resultado["modo"], resumo=resultado["resumo"]), ensure_ascii=False))
        return 0
    except Exception as erro:
        print(json.dumps(dict(
            status="interrompido", modo="auditoria_sem_gravacao", etapa=etapa,
            erro_tipo=type(erro).__name__,
            mensagem="Auditoria interrompida. Detalhes de conexão omitidos; nenhum DML/DDL é emitido pelo auditor.",
        ), ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())