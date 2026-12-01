"""Conferência após carga por chave externa; somente consultas SELECT."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sys
import json
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import importar_catalogo_eletropostos as importador
from scripts.auditar_cargas_seed import ler
from services.catalogo_postos import consultar_catalogo, validar_filtros


def conferir(itens, postos, ofertas, unidade, mapeamento) -> list[dict[str, Any]]:
    """Compara dados reais com a fonte normalizada, sem usar IDs do seed."""
    resultado = []
    for item in itens:
        esperado = item["posto"]
        chave = esperado["mapbox_id"]
        encontrados = [p for p in postos if p["mapbox_id"] == chave]
        divergencias = []
        atual = encontrados[0] if len(encontrados) == 1 else None
        oferta = None
        if atual is None:
            divergencias.append("quantidade_de_estacoes_diferente_de_um")
        else:
            if atual["id"] != mapeamento.get(chave):
                divergencias.append("id_diverge_do_relatorio")
            for campo in importador.COLUNAS:
                valor = atual.get(campo)
                if campo in ("latitude", "longitude") and valor is not None:
                    valor = str(Decimal(str(valor)).quantize(Decimal("0.000001")))
                if valor != esperado[campo]:
                    divergencias.append(campo)
            candidatas = [o for o in ofertas if o["posto_id"] == atual["id"]
                          and o["combustivel_codigo"] == "recarga_eletrica"]
            if len(candidatas) != 1:
                divergencias.append("oferta_de_recarga_ausente_ou_duplicada")
            else:
                oferta = candidatas[0]
        if unidade != "kWh":
            divergencias.append("unidade")
        resultado.append(dict(
            chave_externa=chave, quantidade=len(encontrados),
            id_real=atual["id"] if atual else None,
            esperado=esperado, encontrado=atual, oferta=oferta,
            unidade=unidade, horario_fonte_original=item["horario_fonte_original"],
            divergencias=divergencias,
        ))
    return resultado


def auditar(conn, itens, mapeamento) -> dict[str, Any]:
    chaves = [i["posto"]["mapbox_id"] for i in itens]
    marcas = ",".join(["%s"] * len(chaves))
    with conn.cursor() as cursor:
        destino = ler(cursor, "SELECT DATABASE() AS banco, VERSION() AS versao")
        if len(destino) != 1 or destino[0]["banco"] != "litro_de_ouro" or "tidb" not in destino[0]["versao"].lower():
            raise ValueError("Destino diferente do TiDB litro_de_ouro.")
        postos = ler(cursor, "SELECT id," + ",".join(importador.COLUNAS)
                     + " FROM postos WHERE mapbox_id IN (" + marcas + ")", chaves)
        ofertas = ler(cursor, "SELECT pc.* FROM postos_combustiveis pc JOIN postos p "
                      "ON p.id=pc.posto_id WHERE p.mapbox_id IN (" + marcas + ")", chaves)
        produto = ler(cursor, "SELECT unidade FROM combustiveis WHERE codigo='recarga_eletrica'")
        precos = ler(cursor, "SELECT r.posto_id,COUNT(*) AS quantidade FROM registos_preco r "
                     "JOIN postos p ON p.id=r.posto_id WHERE p.mapbox_id IN (" + marcas
                     + ") GROUP BY r.posto_id", chaves)
    estacoes = conferir(itens, postos, ofertas, produto[0]["unidade"] if len(produto) == 1 else None, mapeamento)
    # Mesmos filtros, limite e serviço de leitura usados pelo GET /postos.
    catalogo = consultar_catalogo(
        conn, None, 25, 500,
        validar_filtros({"combustiveis": "recarga_eletrica", "referencia": "recarga_eletrica"}),
        lambda *_: 0,
    )
    por_id = {p["id"]: p for p in catalogo}
    for estacao in estacoes:
        posto = por_id.get(estacao["id_real"])
        oferta = estacao["oferta"] or {}
        disponivel = oferta.get("disponivel_manual")
        if disponivel is None:
            disponivel = oferta.get("disponivel_osm")
        estacao["precos_existentes"] = sum(p["quantidade"] for p in precos if p["posto_id"] == estacao["id_real"])
        estacao["aparece_no_catalogo"] = posto is not None
        if disponivel in (1, "1") and posto is None:
            estacao["divergencias"].append("ausente_do_catalogo_com_recarga_disponivel")
        if posto:
            recarga = next(p for p in posto["combustiveis"] if p["codigo"] == "recarga_eletrica")
            estacao["recarga_no_catalogo"] = recarga
            if recarga["unidade"] != "kWh" or "estimativa" in recarga:
                estacao["divergencias"].append("unidade_ou_estimativa_no_catalogo")
            if estacao["precos_existentes"] == 0 and recarga["preco"] is not None:
                estacao["divergencias"].append("preco_sem_registro_observado")
    return dict(
        status="ok" if all(not e["divergencias"] for e in estacoes) else "divergencias",
        modo="somente_leitura", capturado_em_utc=datetime.now(timezone.utc).isoformat(),
        estacoes=estacoes, resumo=dict(
            estacoes=len(estacoes), conferidas=sum(not e["divergencias"] for e in estacoes),
            aparecem_no_catalogo=sum(e["aparece_no_catalogo"] for e in estacoes),
            precos_existentes=sum(e["precos_existentes"] for e in estacoes),
        ),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aplicacao", type=Path, required=True)
    parser.add_argument("--relatorio", type=Path, required=True)
    args = parser.parse_args(argv)
    conn = None
    try:
        if args.relatorio.exists() or args.relatorio.suffix.lower() != ".json":
            raise ValueError("Use relatório JSON novo.")
        itens, sha = importador.carregar_fonte(ROOT / "scripts/eletropostos_joao_pessoa_seed.json")
        aplicacao, _ = importador.ler_json(args.aplicacao)
        if aplicacao["status"] != "aplicado" or aplicacao["fonte_sha256"] != sha:
            raise ValueError("Fonte difere da aplicação.")
        mapeamento = {p["mapbox_id"]: p["id"] for p in aplicacao["mapeamento"]}
        if len(mapeamento) != len(itens) or set(mapeamento) != {i["posto"]["mapbox_id"] for i in itens}:
            raise ValueError("Mapeamento difere da fonte.")
        conn, _ = importador.abrir("litro_de_ouro", 30001, True)
        resultado = auditar(conn, itens, mapeamento)
        resultado["fonte_sha256"] = sha
        importador.salvar(args.relatorio, resultado)
        print(json.dumps(dict(status=resultado["status"], resumo=resultado["resumo"])))
        return 0 if resultado["status"] == "ok" else 2
    except Exception as erro:
        print(json.dumps(dict(status="interrompido", erro_tipo=type(erro).__name__, detalhes="omitidos")))
        return 2
    finally:
        if conn is not None:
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
