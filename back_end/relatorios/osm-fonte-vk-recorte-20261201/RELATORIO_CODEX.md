# OSM — captura municipal real validada em 01/12/2026 (Fortaleza)

## Resultado observado

Fonte nova recebida por HTTPS/HTTP1.1 do endpoint VK Maps, sem banco/.env/app. HTTP 200, TLS validado, IPv4, 17,494964 segundos, 88 elementos locais. Validador confirmou município IBGE 2507507, tipos/tags/coordenadas, ausência de remark, duplicatas e data válida. Não demonstra cobertura completa de estabelecimentos da cidade.

- Data-base da fonte: 2026-12-02T01:33:01Z (01/12 às 22:33:01 em Fortaleza).
- SHA256 dos bytes fonte.json: `4ff5610c98ab7e0fdc38afd7e996454d0312a72a8ed593f71e19a22535cec961`.
- Hash da consulta: `681e2e606ce1a64be30ec47baa0047899671e3c619d8ae24722a5bc4ebb151d4`.
- Evidências: fonte.json, manifesto.json e relatorio.json nesta pasta. Nenhuma fonte antiga foi apresentada como nova.

## O que mudou

`scripts/capturar_osm_local.py`: servidor selecionável apenas em lista HTTPS restrita; padrão local agora VK atual. Consulta usa área OSM 3600301405 e mantém filtros boundary/admin_level/IBGE e emissão das tags para validação. Acrescentado bbox -7.25,-35.0,-6.95,-34.7 nos candidatos, em interseção com a área, correspondendo ao recorte já aceito pelo validador. Isso evita a seleção global de área por tags. A área numérica era conhecida pelo arquivo histórico; os dados e tags recebidos nesta captura são novos. ID divergente, tags incompatíveis ou fonte antiga continuam recusados. Relatório inclui ID consultado e hash da consulta.

`tests/test_captura_osm_local.py`: regressões de endpoint permitido/proveniência, consulta municipal/recorte, HTTPS, limite de tempo e recusa de URL arbitrária antes da rede. Total final: 15 testes aprovados (13 anteriores + 2), com transporte simulado. Pyright dirigido aos dois arquivos: zero erros/avisos. Logs testes.log/tipos.log; diff alteracoes.diff.

Não houve aumento de timeout (120 s HTTP/60 s Overpass), alteração de cron/workflows, instalação, commit/push/deploy, consulta ou escrita no TiDB, importação ou processamento de fila.

## Diagnóstico de rede observado nesta sessão

- GET status principal overpass-api.de: 406, TLS válido; não insistido.
- GET status private.coffee: timeout em 15 s; não demonstra indisponibilidade mundial.
- GET status maps.mail.ru: 200. POST mínimo node(1): 200 reconhecido como Overpass em 10,76 s. Consulta municipal anterior: 504 em 37,06 s, registrada em ../osm-fonte-nova-20261201/relatorio.json.
- GET status maps.vk.com: 200. Consulta municipal anterior: 504, registrada em ../osm-fonte-vk-20261201/relatorio.json. Consulta com ID/recorte: 200 em 17,49 s.

A diferença mostra um caminho funcional; não isola definitivamente carga momentânea do servidor, cache ou custo da consulta como única causa. Não equivale a disponibilidade contínua ou validação do runner GitHub.

## Repetição e próximo passo

Dentro de back_end, sempre escolher pasta nova:

```powershell
.\venv\Scripts\python.exe -B scripts/capturar_osm_local.py --servidor https://maps.vk.com/osm/tools/overpass/api/interpreter --saida relatorios/osm-fonte-NOVA-DATA-HORA
```

Próximo passo: usar os bytes desta fonte e seu hash em uma prévia do catálogo contra o banco esperado, somente leitura, seguida de revisão humana de novos/ambíguos/metadados. Nenhuma aplicação foi executada. Os workflows e o outro CLI capturar_fonte_osm.py ainda usam seus caminhos existentes; a captura local bem-sucedida não significa que a automação foi corrigida ou ativada.

Referências oficiais consultadas: [instâncias globais Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API#Instances_with_global_data_coverage), que lista o endpoint VK atual; [Overpass QL](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL), filtros por ID, área e bbox. O protocolo/parser continuam Overpass JSON, com proveniência explícita.
