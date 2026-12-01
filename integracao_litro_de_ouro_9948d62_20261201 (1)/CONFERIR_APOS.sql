-- Apenas SELECT. Conferir junto ao mapeamento do relatorio de aplicacao.
SELECT DATABASE() AS banco, VERSION() AS versao,
 (SELECT COUNT(*) FROM postos WHERE tipo_posto='Eletroposto' OR mapbox_id LIKE 'manual:eletroposto:%') AS eletropostos_candidatos,
 (SELECT COUNT(*) FROM registos_preco) AS precos_total,
 (SELECT COUNT(*) FROM referencias_medias_iniciais) AS referencias_total;

SELECT id,mapbox_id,nome,tipo_posto,latitude,longitude
FROM postos WHERE mapbox_id LIKE 'manual:eletroposto:%' ORDER BY id;

SELECT p.id,p.nome,pc.disponivel_manual,pc.disponivel_osm,pc.manual_atualizado_por
FROM postos p JOIN postos_combustiveis pc ON pc.posto_id=p.id
WHERE p.mapbox_id LIKE 'manual:eletroposto:%' AND pc.combustivel_codigo='recarga_eletrica'
ORDER BY p.id;
