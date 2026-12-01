"""Filtros, ordenação e TopN executados no banco antes de materializar postos."""
import math

from services.consultas_precos import precos_classificados

RAIO_TERRA_M = 6_371_008.8


def selecionar_postos_sql(centro, raio_km, limite, filtros, nomes, incluir_estimativas=False):
    selecionados, referencia, marca, ordem = filtros
    parametros = []
    distancia = "NULL"
    if centro:
        distancia = """2 * 6371008.8 * ASIN(SQRT(LEAST(1.0, GREATEST(0.0,
            POWER(SIN(RADIANS(p.latitude - %s) / 2), 2)
            + COS(RADIANS(%s)) * COS(RADIANS(p.latitude))
            * POWER(SIN(RADIANS(p.longitude - %s) / 2), 2)
        ))))"""
        parametros.extend((centro[0], centro[0], centro[1]))

    # Um intervalo de latitude conservador não perde candidatos no antimeridiano
    # ou perto dos polos. A distância de Haversine faz o corte exato no SQL.
    coordenadas = "p.latitude BETWEEN -90 AND 90 AND p.longitude BETWEEN -180 AND 180"
    if centro:
        delta = math.degrees(raio_km * 1000 / RAIO_TERRA_M)
        coordenadas += " AND p.latitude BETWEEN %s AND %s"
        parametros.extend((max(-90, centro[0] - delta), min(90, centro[0] + delta)))

    parametros.extend((referencia, nomes[referencia][0]))
    media_join = ""
    media = "NULL"
    if incluir_estimativas:
        media_join = """LEFT JOIN referencias_medias_iniciais m
            ON m.posto_id=p.id AND m.combustivel_codigo=%s"""
        parametros.append(referencia)
        media = """CASE WHEN p.tipo_posto='Convencional'
            AND (COALESCE(o.disponivel_manual,o.disponivel_osm) IS NULL
                 OR COALESCE(o.disponivel_manual,o.disponivel_osm) <> 0)
            THEN m.preco END"""

    disponivel = "COALESCE(o.disponivel_manual,o.disponivel_osm)"
    # Oferta desconhecida continua visível sem filtro. Com seleção múltipla,
    # a referência só exibe preço quando sua própria oferta está confirmada.
    pode_exibir = f"({disponivel} IS NULL OR {disponivel} <> 0)"
    if selecionados:
        pode_exibir = f"{disponivel} = 1"
    observado = "CASE WHEN r.preco > 0 THEN r.preco END"
    preco = f"CASE WHEN {pode_exibir} THEN COALESCE({observado}, {media}) END"
    estimativa = f"CASE WHEN {observado} IS NULL AND {media} IS NOT NULL THEN 1 ELSE 0 END"

    filtros_sql = []
    if centro:
        filtros_sql.append("p.distancia_exata <= %s")
        parametros.append(raio_km * 1000)
    if marca == "nao_informada":
        filtros_sql.append("p.marca_filtro IS NULL")
    elif marca:
        filtros_sql.append("p.marca_filtro = %s COLLATE utf8mb4_bin")
        parametros.append(marca.casefold())
    if selecionados:
        filtros_sql.append("""EXISTS (SELECT 1 FROM postos_combustiveis f
            WHERE f.posto_id=p.id AND f.combustivel_codigo IN ("""
            + ",".join(["%s"] * len(selecionados))
            + ") AND COALESCE(f.disponivel_manual,f.disponivel_osm)=1)")
        parametros.extend(selecionados)

    where = " AND ".join(filtros_sql) or "1=1"
    ordenar = (
        "preco_ordem IS NULL, estimativa_ordem, preco_ordem, distancia_exata, id"
        if ordem == "preco" else "distancia_exata, id"
    )
    parametros.append(limite)
    classificados = precos_classificados("r.posto_id IN (SELECT id FROM candidatos)")
    sql = f"""
        WITH candidatos AS (
            SELECT p.id,p.nome,p.bairro,p.endereco,p.latitude,p.longitude,
                p.horario_funcionamento,p.tipo_posto,p.marca,p.marca_origem,
                {distancia} AS distancia_exata,
                CASE LOWER(TRIM(p.marca)) COLLATE utf8mb4_unicode_ci
                    WHEN 'br' THEN 'petrobras' WHEN 'petrobras' THEN 'petrobras'
                    WHEN 'shell' THEN 'shell' WHEN 'ipiranga' THEN 'ipiranga'
                    WHEN 'ypiranga' THEN 'ipiranga' WHEN 'ale' THEN 'ale'
                    WHEN 'texaco' THEN 'texaco' WHEN 'esso' THEN 'esso'
                    ELSE NULLIF(LOWER(TRIM(p.marca)), '')
                END AS marca_filtro
            FROM postos p WHERE {coordenadas}
        ), classificados AS ({classificados}), elegiveis AS (
            SELECT p.*, {preco} AS preco_ordem, {estimativa} AS estimativa_ordem
            FROM candidatos p
            LEFT JOIN postos_combustiveis o
                ON o.posto_id=p.id AND o.combustivel_codigo=%s
            LEFT JOIN classificados r
                ON r.posto_id=p.id AND r.produto=%s AND r.ordem_recente=1
            {media_join}
            WHERE {where}
        )
        SELECT * FROM elegiveis ORDER BY {ordenar} LIMIT %s
    """
    return sql, parametros
