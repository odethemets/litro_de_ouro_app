# Atualização posterior aos relatórios locais — 01/12/2026

Os relatórios VALIDACAO_BLOCOS_5_A_8 e REQUISITOS_E_TESTES e o JSON em
back_end/relatorios/blocos5-8-20261201/resultado-final.json são evidências da
validação local de ca2c2fa. Foram preservados, incluindo os 95 erros gerais
registrados naquela execução. Esta nota registra o avanço posterior na PR #1.

## Resultados posteriores

- Diagnóstico real dos alertas, processar=false: run 46740088959, success.
- Captura OSM real pelo CLI compartilhado: run 46741319996, success, com upload
  do artefato osm-fonte-46741319996-1. Não acessou banco nem aplicou alterações.
- O YAML da PR utiliza o CLI; a main ainda depende da integração da PR.
- Os testes antigos de extração do YAML foram migrados para serviços e CLI reais.
- Pyright nesta branch: 88 erros reproduzidos inicialmente; após correções,
  zero erros/avisos em 150 arquivos. O recorte não foi reduzido e não se adicionou
  supressão de diagnósticos. O relatório original de 95 erros permanece histórico.
- Regressão local completa: 48 suítes, 746 casos unittest e 2 scripts de
  assertivas aprovados, com processos isolados. A suíte migrada da captura passou
  de 19 a 23 casos; os totais de execuções históricas não são somados entre si.
- CI adicionada para backend isolado/Pyright geral e frontend Node/tsc/lint/export
  com URL HTTPS pública. Execução do runner deve ser conferida no SHA correspondente;
  o resultado local não é apresentado como resultado do GitHub.

## Correções dos tipos

Verificações explícitas de resposta/linha/caminho opcionais, tipos de fixtures
mutáveis, retorno JSON heterogêneo do auditor e subclasse tipada da conexão
PyMySQL desconectada usada pelo simulador. Nenhuma regra de preço, autenticação,
Karma, transação ou disponibilidade foi alterada para resolver a tipagem.

## Documentação recebida e limites

Recebidos e acrescentados: relatório dos blocos, matriz e JSON de resultados.
Não foram recebidas as versões locais restantes de front_end/README.md,
docs/RELATORIO_RECEBIDO_2026-11-13.md, git-status-final.txt e da atualização local
original de AUTOMACAO_OSM.md. A PR já atualiza este último para os workflows
reais; é necessário reconciliar eventual conteúdo adicional antes de substituí-lo.

Permanecem pendentes: integração da PR, conferência/ativação de variáveis pela
interface do GitHub, deploy do backend, runtime do export com API HTTPS, tiles
403 e homologação em aparelho físico. A validação HTTP direta Render/Vercel foi
bloqueada pela rede deste ambiente. Overpass e tiles têm endpoints distintos.

Os checks da CI não recebem secrets de produção e não executam migrações,
importações, ensaios de banco descartável ou processamento da fila.
