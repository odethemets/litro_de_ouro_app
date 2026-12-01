"""Último registro por posto/produto, sem alterar elegibilidade ou datas."""


def precos_classificados(condicao):
    """A condição é SQL interno; todos os valores devem usar parâmetros.

    Os dois nomes legados da recarga representam o mesmo produto. Outros nomes
    são preservados, inclusive nas rotas legadas de preços atuais.
    """
    return f"""
        SELECT r.*,
            CASE WHEN r.tipo_combustivel = 'Recarga Elétrica (kWh)'
                 THEN 'Recarga Elétrica' ELSE r.tipo_combustivel END AS produto,
            ROW_NUMBER() OVER (
                PARTITION BY r.posto_id,
                    CASE WHEN r.tipo_combustivel = 'Recarga Elétrica (kWh)'
                         THEN 'Recarga Elétrica' ELSE r.tipo_combustivel END
                ORDER BY r.data_registro DESC, r.id DESC
            ) AS ordem_recente
        FROM registos_preco r
        WHERE {condicao}
    """
