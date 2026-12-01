# OSM com fonte arquivada e conferida — 01/12/2026

## Problema observado

A preparação da operação 46757908542 falhou na captura, antes do banco.
Na tentativa 2, a Overpass apresentou URLError/OSError errno 101 e depois
TimeoutError. O relatório arquivado registra mysql_consultado=false,
gravacao_banco_habilitada=false e OSMIndisponivel. Esses sinais não comprovam
uma causa exclusiva de IPv6 nem uma falha TLS ou no TiDB.

Uma captura anterior do mesmo dia, run 46756718986, foi bem-sucedida e comparada
com litro_de_ouro: 55 existentes, zero novos, 9 ambíguos, 24 sem nome válido,
cinco propostas de disponibilidade OSM. Fonte e relatório foram conferidos
contra seus manifests; a fonte dos dois artefatos é idêntica byte a byte.

## Operação com a mesma fonte revisada

Em Actions → OSM - operacao controlada → Run workflow, preencha os três campos
abaixo juntos. Deixá-los todos vazios mantém a captura nova como padrão.
Não há reutilização automática depois de uma falha.

| Campo | Referência conferida nesta revisão |
| --- | --- |
| fonte_run_id | 46756718986 |
| fonte_artefato_id | 15545384399 |
| fonte_sha256 | d39cfb8e7033eba6712f57ffeee9201cf11e92d3380e2cb2bb84be372ddf3d33 |

Comece com aplicar desmarcado. O fluxo verifica o artefato, o repositório,
a branch main e o sucesso da tentativa de origem. Após o download oficial,
confere os bytes contra o hash revisado, o manifesto, o relatório, o município
e a validade temporal original. A data-base não é atualizada artificialmente.

A prévia manual sem escrita também pode ser executada numa branch da própria
PR para validar essa integração. Aplicação e cron mantêm a exigência de main.
O script de aplicação conserva sua checagem independente da branch/tentativa.
O workflow não aceita artefato de fork, backup ou captura malsucedida/expirada.

origem_fonte.json identifica a execução, tentativa, artefato, commit e hash.
O artefato operacional também passa a incluir preparar/backup_catalogo.json
quando produzido, inclusive na preparação sem escrita. É um snapshot reduzido
do catálogo/ofertas no escopo; não é um backup completo do TiDB.

## Proposta conferida

- Posto 35, Posto Opção: etanol.
- Posto 53, BR: etanol e diesel.
- Posto 54, Posto Opção Altiplano: etanol e diesel.

São cinco relações de oferta já existentes. A prévia anterior não revela seus
valores prévios; a atualização pode ser apenas da data OSM. A origem são tags
explícitas da fonte. Não há preço, Karma, exclusão, alteração manual ou novo posto
no plano revisado. O plano real é reconstruído contra o estado atual e pode
mudar se houve intervenção posterior no catálogo; decisões manuais prevalecem.

## Etapa de escrita permanece separada

Depois de conferir a preparação, uma nova execução com aplicar marcado usa os
secrets OSM_WRITE_DB_* e arquiva o backup antes da escrita. O hash da fonte,
estado, assinatura do plano e prazo de duas horas do backup são conferidos.
O prazo original da fonte continua em até 30 dias, com tolerância de cinco
minutos para futuro. Fonte antiga não é apresentada como captura nova.

Para a primeira aplicação da proposta acima, limites estreitos são
OSM_MAX_NOVOS=0 e OSM_MAX_METADADOS=5. Se o plano exceder os limites, requer nova
revisão; os limites não identificam individualmente os produtos autorizados.

O histórico de falhas continua obrigatório. A falha de main 46757908542 foi
conferida: a captura falhou e operar foi ignorado, sem escrita. Se ela continuar
sendo a última falha, sua referência é OSM_FALHA_REVISADA_RUN_ID=46757908542.
Uma falha posterior exige conferência própria; não copiar seu ID só para passar
a barreira. A escrita exige uma execução nova, run_attempt=1. Reexecutar jobs
antigos não satisfaz essa condição.

A atualização não habilita cron, não altera secrets/variáveis nem executa
aplicação por si só. A captura futura continua dependente da rede e do serviço
Overpass. Tiles do mapa são um serviço distinto.
