-- Fila mínima para retomar limpeza após falha entre Dropbox e banco.
CREATE TABLE retencao_arquivos (
 id CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 categoria VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 caminho VARCHAR(500) NOT NULL,
 versao VARCHAR(128) NOT NULL,
 contexto JSON NOT NULL,
 estado VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT 'planejado',
 criado_em DATETIME NOT NULL,
 removido_em DATETIME NULL,
 PRIMARY KEY(id),
 KEY idx_retencao_estado(estado,id),
 CONSTRAINT ck_retencao_estado CHECK (estado IN ('planejado','removido'))
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
