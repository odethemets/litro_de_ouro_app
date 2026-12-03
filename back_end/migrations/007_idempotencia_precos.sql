-- Recibos mínimos: sem GPS, senha, foto ou token. Excluídos junto com a conta.
CREATE TABLE pedidos_preco (
 usuario_id INT NOT NULL,
 chave CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 assinatura CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 resposta JSON NOT NULL,
 criado_em DATETIME NOT NULL,
 PRIMARY KEY (usuario_id,chave),
 CONSTRAINT fk_pedido_preco_usuario FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
