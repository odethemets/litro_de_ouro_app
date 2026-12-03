"""Desfaz efeitos dos votos antes da cascata de exclusão; mesma transação."""
from services.atividade_alertas import registrar_karma


def retirar_votos(cursor, usuario_id):
    # A conta excluída já está bloqueada pelo chamador. A rota de votos também
    # bloqueia essa conta, impedindo voto/troca enquanto a exclusão está em curso.
    cursor.execute("""
        SELECT DISTINCT r.usuario_id AS autor_id
        FROM votos_registos v JOIN registos_preco r ON r.id=v.registo_id
        WHERE v.usuario_id=%s AND r.usuario_id<>%s ORDER BY r.usuario_id
    """, (usuario_id, usuario_id))
    for autor in cursor.fetchall():
        cursor.execute("SELECT id FROM usuarios WHERE id=%s FOR UPDATE", (autor["autor_id"],))
    # Leitura atual após locks; não reutiliza snapshot anterior à espera.
    cursor.execute("""
        SELECT v.id,v.registo_id,v.tipo_voto,r.usuario_id AS autor_id
        FROM votos_registos v JOIN registos_preco r ON r.id=v.registo_id
        WHERE v.usuario_id=%s AND r.usuario_id<>%s
        ORDER BY r.usuario_id,r.id,v.id FOR UPDATE
    """, (usuario_id, usuario_id))
    for voto in cursor.fetchall():
        delta = -1 if voto["tipo_voto"] == "positivo" else 1
        cursor.execute("""
            UPDATE registos_preco SET confianca_score=COALESCE(confianca_score,1)+%s
            WHERE id=%s
        """, (delta, voto["registo_id"]))
        # Soma o efeito real das trocas, sem presumir que houve crédito de Karma
        # (por exemplo, uma avaliação de preço administrativo).
        cursor.execute("""
            SELECT COALESCE(SUM(pontos),0) AS pontos FROM historico_karma
            WHERE usuario_id=%s AND registo_id=%s AND origem LIKE %s
        """, (voto["autor_id"], voto["registo_id"], f"voto:{voto['id']}:%"))
        pontos = cursor.fetchone()["pontos"]
        if pontos:
            registrar_karma(cursor, voto["autor_id"], -int(pontos),
                f"exclusao-voto:{voto['id']}", "Estorno de avaliação removida",
                voto["registo_id"], estorno=True)
    cursor.execute("DELETE FROM votos_registos WHERE usuario_id=%s", (usuario_id,))
