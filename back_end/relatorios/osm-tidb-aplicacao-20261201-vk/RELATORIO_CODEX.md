# OSM × TiDB — prévia, aplicação e conferência

Execução em 01/12/2026, noite, America/Fortaleza (artefatos UTC em 02/12). Banco esperado: litro_de_ouro. Aplicação autorizada pelo responsável após revisão das mudanças seguras. Nenhum commit Git, push, deploy, migração ou alteração de cron/env.

## Fonte e prévia

Mesmos bytes da captura municipal VK nova: SHA256 `4ff5610c98ab7e0fdc38afd7e996454d0312a72a8ed593f71e19a22535cec961`, data-base 2026-12-02T01:33:01Z. A fonte contém 88 elementos locais e a área administrativa; o parser registra um elemento descartado na leitura (a área não é posto).

Prévia em ../osm-tidb-previa-20261201-vk/relatorio.json: 0 novos, 55 existentes, 9 ambíguos e 24 ignorados. Cinco metadados planejados, nenhuma alteração na prévia. O estado anterior consultado está em estado-anterior.json nessa pasta.

## Mudanças aplicadas

| Posto | Produto | Disponibilidade OSM antes/depois | Data OSM anterior (UTC) | Data OSM após (UTC) |
| --- | --- | --- | --- | --- |
| 35 — Posto Opção | Etanol | 1 → 1 | 2026-11-19 01:46:15 | 2026-12-02 01:33:01 |
| 53 — BR | Etanol | 1 → 1 | 2026-11-19 01:46:15 | 2026-12-02 01:33:01 |
| 53 — BR | Diesel | 1 → 1 | 2026-11-19 01:46:15 | 2026-12-02 01:33:01 |
| 54 — Posto Opção Altiplano | Etanol | 1 → 1 | 2026-11-19 01:46:15 | 2026-12-02 01:33:01 |
| 54 — Posto Opção Altiplano | Diesel | 1 → 1 | 2026-11-19 01:46:15 | 2026-12-02 01:33:01 |

Foi renovada somente a data de verificação de cinco ofertas já positivas, sustentada pelas tags explícitas da fonte mais recente. Nenhum posto inserido/vinculado, marca alterada, preço/Karma/evento criado ou usuário criado. Disponibilidade manual permaneceu null nessas cinco linhas. A rotina preserva dados manuais e não interpreta ausência de tag como oferta negativa.

## Proteções e aplicação

Executado o serviço existente sincronizar_osm_online/sincronizar, com banco/hash/migrações conferidos, TLS e transação pessimista TiDB. Backup salvo antes das alterações em backup_metadados.json (55 postos e 9 ofertas do conjunto consultado; não é backup integral do banco).

O script operacional ../osm-tidb-previa-20261201-vk/aplicar_conferido.py acrescenta validação do plano reconstruído sob locks: os itens do catálogo e o plano de metadados devem corresponder exatamente à prévia; qualquer inserção/vínculo inesperado é recusado e revertido. Não modifica o serviço do aplicativo. A conferência dos valores gravados ocorre antes do commit. O retorno foi status ok, 5 metadados aplicados; artefatos e hashes em manifesto.json.

## Validação

- Antes da operação: venv Python, `-B -m unittest discover -s tests -p test_osm_online.py -v`: **22 testes aprovados**, 0,643 s. SQLite em memória e comandos de servidor/schema simulados; não são testes de escrita no TiDB real.
- Após commit: leitura nova dos cinco registros confirmou disponibilidade=1, manual=null e data esperada. Evidência: conferencia-ofertas.json, conferido=true.
- Nova prévia real, somente leitura, mesma fonte/hash: ../osm-tidb-conferencia-20261201-vk/relatorio.json, **0 metadados pendentes**, 0 novos, 55 existentes, 9 ambíguos e 24 ignorados. Isso confirma idempotência desta aplicação para o estado observado.

Comando da prévia/conferência, dentro de back_end (cada execução com saída nova):

```powershell
.\venv\Scripts\python.exe -B scripts/sincronizar_osm_online.py --arquivo relatorios/osm-fonte-vk-recorte-20261201/fonte.json --sha256 4ff5610c98ab7e0fdc38afd7e996454d0312a72a8ed593f71e19a22535cec961 --banco litro_de_ouro --env-file .env --dry-run --saida relatorios/osm-tidb-conferencia-20261201-vk
```

Aplicação: `.\venv\Scripts\python.exe -B relatorios/osm-tidb-previa-20261201-vk/aplicar_conferido.py`. O diretório de saída já existe: não reexecutar esperando sobrescrita. Não houve falha de conexão/commit nesta operação. Credenciais não foram impressas nem alteradas.

## Pendências

Os 9 ambíguos e 24 ignorados ficaram intactos, sem fusão/vínculo forçado. Material para revisão humana em ../osm-revisao-humana-20261201-vk/revisao.csv e revisao.json, com identificação OSM, candidatos e motivos; nenhuma decisão preenchida automaticamente. Próxima ação: revisar esses casos individualmente, especialmente duplicatas node/way e locais sem nome. Automação GitHub e comportamento visual do app não foram homologados por esta operação.

Código de produto não foi alterado nesta etapa. Os diffs do capturador/testes visíveis no Git pertencem à etapa anterior; preservados.
