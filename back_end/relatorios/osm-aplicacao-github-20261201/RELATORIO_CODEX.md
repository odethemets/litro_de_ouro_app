# OSM — aplicação completa no GitHub Actions

## Resultado

[Execução46792714160](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46792714160), main, primeira tentativa, **concluída com sucesso** com aplicar=true. Captura nova → preparação → backup arquivado → aplicação → conferência sem escrita → artefatos finais: todos aprovados. As verificações opcionais de fonte arquivada foram puladas porque os inputs ficaram vazios.

Revisão efetivamente executada: `83b9b50ec3d78e5d6c219eaea6e8dbd40d493ee1`. Antes do dispatch detectamos dois commits posteriores a6b2b064; foram conferidos workflow, script/testes de fonte arquivada e documentação. O núcleo de aplicação não mudou nesse intervalo. Não se sobrescreveram essas alterações ou a árvore local. A primeira conferência da revisão interrompeu antes do dispatch; não houve uma execução extra de escrita.

Execução UTC02/12/2026, equivalente à noite de01/12 em Fortaleza. Disparo confirmado HTTP204. Limites observados mantidos:20 novos/1000 metadados; banco litro_de_ouro. Histórico conferido antes do dispatch: nenhuma operação em andamento, última falha46760242104 já reconhecida pela variável autorizada. Nenhuma variável, secret, cron, permissão ou código de produto foi alterado nesta etapa.

## Mudanças reais

Cinco relações já existentes permaneceram com disponivel_osm=1; somente a data OSM foi renovada de2026-12-02T01:33:01Z para2026-12-02T02:07:35Z:

| Posto | Produto |
| --- | --- |
|35 — Posto Opção|Etanol|
|53 — BR|Etanol|
|53 — BR|Diesel|
|54 — Posto Opção Altiplano|Etanol|
|54 — Posto Opção Altiplano|Diesel|

Prévia/aplicação:0 novos,55 existentes,9 ambíguos,24 ignorados;0 inseridos/0 vinculados. Cinco metadados planejados e aplicados. Preços modificados=0; usuários criados=0. Código revisado não escreve preços, Karma ou eventos nessa operação. Campos manuais foram preservados pelas condições do plano/SQL; os cinco tinham disponibilidade manual null. Comparação detalhada em alteracoes.json.

Conferência posterior no mesmo workflow: statusok, **0 novos/0 metadados pendentes**,0 metadados aplicados em leitura. Isso confirma a aplicação e idempotência para a mesma fonte/estado observado. Não é teste de todos os fluxos do app, tiles ou aparelho.

## Fonte, backup e evidências

- Captura municipal VK: HTTP200, HTTP1.1, TLS verificado, IPv4,12,191623s,88 elementos; data-base2026-12-02T02:07:35Z.
- SHA256 da fonte: `96e9542da330ac59c1374a09b7ee59b5d97dd6c17755f619ee55a794e0bf75e5`.
- Artefato fonte: osm-fonte-46792714160-1, ID15562925891.
- Artefato backup: osm-backup-46792714160-1, ID15562881107. Upload concluído antes do passo de aplicação; retenção configurada90dias. Snapshot reduzido, não backup integral do banco.
- SHA256 dos bytes de backup_catalogo.json: `1a190b6885062b7aba1fa141289e4e1ad4d1ee79e8c31297bd8209ae274a448c`.
- Artefato operação: osm-operacao-46792714160-1, ID15561809117, com relatórios preparar/aplicar/conferir, fonte, backup e revisão; retenção30dias.

Os três artefatos oficiais foram baixados pelo conector GitHub e inspecionados. fonte.json de captura e preparação são byte a byte iguais; backup_catalogo.json no artefato operacional é idêntico ao artefato de backup. conferencia-artefatos.json registra resultados/hashes; JSON/CSV extraídos em captura-artefato/, backup-artefato/ e operacao-artefato/. ZIP não foi entregue. Captura/reserva do dispatch em captura.json, disparo.json e execucao.json; o status inicial de execucao.json é substituído pelo retrato final ao encerrar.

## Testes da execução

Runner Ubuntu24.04/Python3.12.16, no SHA acima:

- Job fonte: **54 testes**, distribuídos em3 contrato do workflow,11 captura robusta,20 CLI local,20 batch.
- Job operar: **80 testes**, distribuídos em21 fonte arquivada,22 sincronização online,21 operação,5 revisão humana,11 isolamento/configuração da prévia.

São testes isolados com mocks/SQLite; não somar execuções históricas/repetidas. Além deles, esta execução comprova o caminho real de rede, TiDB, backup, commit e conferência. Não se executou suite local extra para apenas escrever documentação.

## Manutenção e problema adicional identificado

Guia criado em `C:\litro_de_ouro\docs\GUIA_OSM_USO_E_MANUTENCAO.md`: uso manual, cron, variáveis, leitura de resultados, falhas, commit incerto, backup e cuidados com fontes arquivadas.

Foi reproduzida uma incompatibilidade do caminho opcional de fonte arquivada da revisão83b9b50: o novo validador exige manifesto status=ok/mapa sha256, enquanto o capturador publicado gera mapa arquivos. O teste usou os bytes reais desta captura e o script remoto exato, numa cópia de auditoria, sem rede/banco; resultado `manifesto_ou_relatorio_de_captura_incompativel`. Evidência em reproducao-contrato-arquivado.json; cópia do script em validar_fonte_arquivada_83b9b50.py. Os testes unitários atuais dessa opção usam manifestos sintéticos do formato antigo e não cobrem a combinação com o produtor novo. O fluxo normal que acabou de aplicar não passa por essa opção e foi aprovado até o fim. Nenhum manifesto foi adulterado e nenhuma proteção foi relaxada. Corrigir e testar esse contrato antes de depender de recuperação por fonte arquivada.

Prioridades restantes: alinhar esse contrato; responsável e alertas de falha/falta de atualização; controle de variação anormal da fonte; ensaio de restauração/retenção de backup completo; observar o primeiro cron real (próxima previsão07/12 às06:17Fortaleza). A agenda e a proteção para falhas futuras continuam ativas. O run manual aprovado não garante disponibilidade contínua de servidores públicos e não substitui observar o cron.
