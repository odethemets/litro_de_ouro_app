-- Carga controlada de Eletropostos + Preços Iniciais via Conta Admin (João Pessoa - PB)
-- Compatível com MySQL 8.4 e TiDB (schema_base + migrações 001..006).
-- Regra da conta Admin: não recebe Karma (+0), não dispara notificações em massa e dispensa geofence.

START TRANSACTION;

-- Resolve o ID real da conta administrativa pelo e-mail oficial verificado.
SET @admin_id = (
  SELECT `id`
  FROM `usuarios`
  WHERE LOWER(TRIM(`email`)) = 'litrodeourooficial@gmail.com'
    AND `email_verificado` = 1
  LIMIT 1
);

-- 1. Inserção/Atualização idempotente na tabela `postos` (IDs 56..67)
INSERT INTO `postos` (
  `id`, `mapbox_id`, `nome`, `endereco`, `bairro`, `cidade`, `uf`,
  `latitude`, `longitude`, `horario`, `tipo_posto`, `marca`, `marca_origem`
) VALUES
(56, 'manual:eletroposto:joy_energy_manaira', 'Joy Energy Manaíra', 'Av. Monteiro da Franca, 45', 'Manaíra', 'João Pessoa', 'PB', -7.10864200, -34.83295400, 'Todos os dias, das 7h às 19h', 'Eletroposto', 'Joy Energy', 'manual'),
(57, 'manual:eletroposto:lb_cargasolar_cabo_branco', 'LB CargaSolar - Eletroposto', 'Av. Antônio Lira, 830', 'Cabo Branco', 'João Pessoa', 'PB', -7.14152100, -34.81534200, '24 horas', 'Eletroposto', 'Tupimob', 'manual'),
(58, 'manual:eletroposto:zon_charge_costa_e_silva', 'Estação Zon Charge Costa e Silva', 'R. Industrial Luís Carlos Crispim Pímentel, 483-619', 'Costa e Silva', 'João Pessoa', 'PB', -7.16842000, -34.87581000, '24 horas', 'Eletroposto', 'Tupimob', 'manual'),
(59, 'manual:eletroposto:posto_pichilau_corredor_verde', 'Eletroposto Posto Pichilau (Corredor Verde)', 'R. Industrial Luís Carlos Crispim Pímentel, 483', 'Costa e Silva', 'João Pessoa', 'PB', -7.16865000, -34.87605000, '24 horas', 'Eletroposto', 'Neoenergia', 'manual'),
(60, 'manual:eletroposto:br101_mario_covas_315', 'Eletroposto Rodovia Mário Covas (BR-101)', 'Rod. Gov. Mário Covas, 315', 'Costa e Silva', 'João Pessoa', 'PB', -7.16589000, -34.87692000, '24 horas', 'Eletroposto', 'Independente', 'manual'),
(61, 'manual:eletroposto:vapt_bairro_dos_estados', 'Estação de Carregamento VAPT', 'Av. Piauí, 623', 'Estados', 'João Pessoa', 'PB', -7.11498000, -34.85341000, '24 horas', 'Eletroposto', 'VAPT', 'manual'),
(62, 'manual:eletroposto:camilo_de_holanda_centro', 'Eletroposto Av. Camilo de Holanda', 'Av. Camilo de Holanda, 670', 'Centro', 'João Pessoa', 'PB', -7.12284000, -34.87812000, '24 horas', 'Eletroposto', 'Independente', 'manual'),
(63, 'manual:eletroposto:sinapse_solar_cuia', 'Estação Sinapse Solar (Viella Móveis)', 'R. Abelardo Targino da Fonseca, 375', 'Cuiá', 'João Pessoa', 'PB', -7.18543000, -34.85674000, '24 horas', 'Eletroposto', 'Tupimob', 'manual'),
(64, 'manual:eletroposto:pg_prime_epitacio_pessoa', 'Eletroposto PG Prime João Pessoa', 'Av. Pres. Epitácio Pessoa, 2060', 'Cabo Branco', 'João Pessoa', 'PB', -7.11942000, -34.84615000, '24 horas', 'Eletroposto', 'PG Prime', 'manual'),
(65, 'manual:eletroposto:tupi_br230_cristo', 'Estação Tupi BR-230 (Cristo Redentor)', 'BR-230, KM 27,1, s/n, loja 101', 'Cristo Redentor', 'João Pessoa', 'PB', -7.15268000, -34.87241000, '24 horas', 'Eletroposto', 'Tupimob', 'manual'),
(66, 'manual:eletroposto:mangabeira_shopping', 'Eletroposto Mangabeira Shopping', 'Av. Hilton Souto Maior', 'Mangabeira', 'João Pessoa', 'PB', -7.16748000, -34.83749000, 'Segunda a sábado das 10h às 22h; domingo das 11h30 às 22h', 'Eletroposto', 'Mangabeira Shopping', 'manual'),
(67, 'manual:eletroposto:manaira_shopping', 'Eletroposto Manaíra Shopping', 'R. Manoel Arruda Cavalcante, 805', 'Manaíra', 'João Pessoa', 'PB', -7.09725000, -34.84498000, 'Segunda a sábado das 10h às 22h; domingo das 12h às 22h', 'Eletroposto', 'Manaíra Shopping', 'manual')
ON DUPLICATE KEY UPDATE
  `nome` = VALUES(`nome`),
  `endereco` = VALUES(`endereco`),
  `bairro` = VALUES(`bairro`),
  `cidade` = VALUES(`cidade`),
  `uf` = VALUES(`uf`),
  `latitude` = VALUES(`latitude`),
  `longitude` = VALUES(`longitude`),
  `horario` = VALUES(`horario`),
  `tipo_posto` = VALUES(`tipo_posto`),
  `marca` = VALUES(`marca`),
  `marca_origem` = VALUES(`marca_origem`);

-- 2. Vínculo de oferta exclusiva `recarga_eletrica` (disponivel_manual = 1)
INSERT INTO `postos_combustiveis` (
  `posto_id`, `combustivel_codigo`, `disponivel_osm`, `disponivel_manual`,
  `manual_atualizado_em`, `manual_atualizado_por`
)
SELECT
  `id`, 'recarga_eletrica', NULL, 1, UTC_TIMESTAMP(), @admin_id
FROM `postos`
WHERE `tipo_posto` = 'Eletroposto'
  AND `mapbox_id` LIKE 'manual:eletroposto:%'
ON DUPLICATE KEY UPDATE
  `disponivel_manual` = 1,
  `manual_atualizado_em` = UTC_TIMESTAMP(),
  `manual_atualizado_por` = COALESCE(VALUES(`manual_atualizado_por`), `manual_atualizado_por`);

-- 3. Inserção idempotente das tarifas iniciais em kWh (apenas se @admin_id existir)
INSERT INTO `registos_preco` (
  `posto_id`, `usuario_id`, `tipo_combustivel`, `preco`, `confianca_score`, `data_registro`
)
SELECT
  v.`posto_id`,
  @admin_id,
  'Recarga Elétrica (kWh)',
  v.`preco`,
  1,
  NOW()
FROM (
  SELECT 56 AS `posto_id`, 2.15 AS `preco`
  UNION ALL SELECT 57, 1.95
  UNION ALL SELECT 58, 2.00
  UNION ALL SELECT 59, 1.90
  UNION ALL SELECT 60, 2.05
  UNION ALL SELECT 61, 2.10
  UNION ALL SELECT 62, 2.00
  UNION ALL SELECT 63, 1.98
  UNION ALL SELECT 64, 1.90
  UNION ALL SELECT 65, 1.99
) AS v
INNER JOIN `postos` p ON p.`id` = v.`posto_id`
WHERE @admin_id IS NOT NULL
  AND NOT EXISTS (
    SELECT 1
    FROM `registos_preco` rp
    WHERE rp.`posto_id` = v.`posto_id`
      AND rp.`usuario_id` = @admin_id
      AND rp.`tipo_combustivel` = 'Recarga Elétrica (kWh)'
  );

-- Auditoria antes do COMMIT
SELECT
  @admin_id AS admin_id_resolvido,
  COUNT(*) AS total_eletropostos_ativos
FROM `postos`
WHERE `tipo_posto` = 'Eletroposto'
  AND `mapbox_id` LIKE 'manual:eletroposto:%';

COMMIT;