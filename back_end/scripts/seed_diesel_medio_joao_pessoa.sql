-- Carga controlada de Preço Médio de Diesel (Diesel S10 — R$ 7,08/L) via Conta Admin
-- Referência: Levantamento ANP João Pessoa/PB (15/11/2026 a 21/11/2026 — Diesel S10)
-- Compatível com MySQL 8.4 e TiDB (schema_base + migrações 001..006).

START TRANSACTION;

-- Resolve o ID real da conta administrativa pelo e-mail oficial verificado.
SET @admin_id = (
  SELECT `id`
  FROM `usuarios`
  WHERE LOWER(TRIM(`email`)) = 'litrodeourooficial@gmail.com'
    AND `email_verificado` = 1
  LIMIT 1
);

-- 1. Garante vínculo de oferta `diesel` (disponivel_manual = 1) nos postos convencionais
INSERT INTO `postos_combustiveis` (
  `posto_id`, `combustivel_codigo`, `disponivel_osm`, `disponivel_manual`,
  `manual_atualizado_em`, `manual_atualizado_por`
)
SELECT
  `id`, 'diesel', NULL, 1, UTC_TIMESTAMP(), @admin_id
FROM `postos`
WHERE `tipo_posto` = 'Convencional'
ON DUPLICATE KEY UPDATE
  `disponivel_manual` = COALESCE(`disponivel_manual`, 1),
  `manual_atualizado_em` = COALESCE(`manual_atualizado_em`, UTC_TIMESTAMP()),
  `manual_atualizado_por` = COALESCE(`manual_atualizado_por`, VALUES(`manual_atualizado_por`));

-- 2. Publicação idempotente do preço médio de referência (Diesel = R$ 7,08) pela conta Admin
INSERT INTO `registos_preco` (
  `posto_id`, `usuario_id`, `tipo_combustivel`, `preco`, `confianca_score`, `data_registro`
)
SELECT
  p.`id`,
  @admin_id,
  'Diesel',
  7.08,
  1,
  NOW()
FROM `postos` p
WHERE p.`tipo_posto` = 'Convencional'
  AND @admin_id IS NOT NULL
  AND NOT EXISTS (
    SELECT 1
    FROM `registos_preco` rp
    WHERE rp.`posto_id` = p.`id`
      AND rp.`usuario_id` = @admin_id
      AND rp.`tipo_combustivel` = 'Diesel'
  );

-- Auditoria antes do COMMIT
SELECT
  @admin_id AS admin_id_resolvido,
  COUNT(*) AS total_postos_com_diesel
FROM `postos_combustiveis`
WHERE `combustivel_codigo` = 'diesel'
  AND `disponivel_manual` = 1;

COMMIT;