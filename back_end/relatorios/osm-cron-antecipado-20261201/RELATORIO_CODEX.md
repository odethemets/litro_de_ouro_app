# OSM — teste de antecipação do cron e restauração

## Resultado

Cron antecipado e depois **restaurado integralmente**, como autorizado. O GitHub não criou nova execução com evento schedule durante a janela observada; por isso o disparo automático **não foi comprovado**. Nenhum workflow_dispatch foi usado para substituir essa evidência e nenhuma aplicação no TiDB foi executada por este teste.

As execuções manuais anteriores de captura/aplicação e de fonte arquivada continuam como evidência do funcionamento dessas etapas, não do agendador.

## Configuração e horários

- Original e final: `17 9 * * 1`, segunda-feira09:17UTC /06:17Fortaleza.
- Temporário: `42 2 2 12 *`, alvo02/12/2026 às02:42UTC /01/12 às23:42Fortaleza.
- Publicado antes do alvo, aproximadamente02:35UTC: commit `656a811171493747ba98a92609df64b1247bb940`.
- Janela de observação prevista até03:12UTC /02/12 às00:12Fortaleza. Última consulta anterior à restauração:03:12:37UTC, sem novo schedule. O último-status.json também registra a consulta posterior à restauração.
- Restauração: commit `56d2cdafdba3ac8c83ed098bd073a5806dadba13`.
- Blob original/restaurado: `dc2252cb206569c2460ea297c8b106d8a8d48079`, igualdade exata dos conteúdos confirmada por nova leitura do main. A agenda temporária foi removida. O cron sem campo de ano repetiria anualmente se fosse deixado; não ficou pendente.

## Proteções e verificações

Antes do teste: workflow active, nenhuma operação concorrente, OSM_OPERACAO_AGENDADA=true, OSM_ESCRITA_AGENDADA=true, banco esperado litro_de_ouro, limites20 novos/1000metadados e última falha46760242104 reconhecida. Nenhuma variável, secret, credencial, limite, backup ou proteção de histórico foi alterada. A única alteração remota foi o bloco de cron/comentários, seguido de sua reversão. A árvore local foi preservada.

Durante a espera foram conferidos os runs do evento schedule e também os runs recentes do main sem filtro de evento. Não apareceu execução nova. Conferimos workflow ainda ativo e main no commit temporário esperado, com autor/committer odethemets. A data HTTP da API e a hora UTC local coincidiam, sem indício de erro de fuso/relógio. A página pública GitHub Status declarava Actions operacional; isso não identifica a causa individual da ausência do evento.

Não houve erro de captura/SQL neste teste, pois essas etapas não chegaram a ser iniciadas pelo cron. Não se deve atribuir a ausência de evento ao Overpass, ao TiDB ou à indisponibilidade mundial do GitHub sem evidência adicional.

## Evidências

cron.json registra plano, horário e hashes; preflight.json, schedule-anterior.json e registro-workflow.json descrevem o estado observado; workflow-original.yml preserva o original; observacoes.jsonl/ultimo-status.json registram consultas; restauracao.json comprova reversão e igualdade de conteúdo. O script consultar_schedule.py só lê metadados públicos e grava a observação local, sem disparar jobs ou acessar o banco.

Nenhuma suíte de produto foi repetida para a alteração reversível de cron; a evidência pertinente era o evento real do agendador. Não foi criado um novo agendador externo nem habilitado outro fluxo paralelo. O guia local GUIA_OSM_USO_E_MANUTENCAO.md recebeu o procedimento de antecipação e restauração.

## Limite e próximos passos

A documentação do GitHub explica que eventos schedule podem atrasar e, sob carga, ser descartados. Esta janela negativa não comprova que o cron semanal nunca executará nem que existe defeito no código OSM. Também não permite afirmar que a integração do agendador foi homologada.

Manter a agenda normal e conferir sua próxima execução real (07/12/2026 às06:17Fortaleza, sujeita ao despacho do GitHub). Para operação que exija horário garantido, avaliar monitoramento de ausência de execução e, se necessário, agendador externo apropriado, preservando a mesma validação/backup/limites. Nenhuma dessas mudanças foi feita nesta etapa. Não adianta aumentar timeout Overpass para resolver um evento de workflow que nem foi criado.

Referências: [GitHub — evento schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), [GitHub Status](https://www.githubstatus.com/).
