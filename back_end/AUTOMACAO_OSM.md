# Automação OSM — Litro de Ouro

Validação atual: [blocos 5 a 8, em 01/12/2026](../docs/VALIDACAO_BLOCOS_5_A_8_2026-12-01.md).
As seções de `osm_sync.yml` descrevem a compatibilidade legada. A integração
nova fonte/operação está em “Captura compartilhada para workflow”; não confundir
os secrets legados desse importador com o destino TiDB atual.

## Objetivo

Importar postos e eletropostos disponíveis na OSM dentro da área
administrativa de João Pessoa.

A listagem GET /postos continua consultando somente o MySQL.
A busca externa e a importação são administrativas.

Não há migrações de banco neste bloco.

## Arquivos

- services/osm_service.py
- scripts/importar_postos_osm.py
- requirements-osm.txt
- tests/test_osm_batch.py
- ../.github/workflows/osm_sync.yml

O grid_postos.py existente deve exportar classificar_lugar.
Não é necessário substituí-lo por causa deste pacote.

## Regras de gravação

- Prévia por padrão.
- Gravação exige --aplicar.
- Somente candidatos novos com tag OSM name válida são inseridos.
- Brand/operator isolados não autorizam inclusão.
- Postos sem nome ficam no relatório.
- Ambiguidades ficam no relatório.
- Postos existentes não são atualizados.
- Não há associação automática de IDs a cadastros manuais.
- Não há exclusão automática.
- Preços, votos, karma e históricos não são modificados.

O importador compara também os candidatos nomeados entre si.
Se dois objetos OSM estiverem próximos, ambos ficam para revisão,
independentemente da ordem de processamento.

## Delimitação municipal

A consulta utiliza:

- boundary=administrative
- admin_level=8
- IBGE:GEOCODIGO=2507507

A própria área deve estar presente na resposta.
Ausência, duplicidade ou código divergente impede a importação.

Não há fallback automático para caixa retangular.

Para ways e relations, a Overpass considera a geometria do objeto.
O mapa exibe seu center. Objetos que cruzam a divisa podem exigir
revisão; não há um teste adicional do centroide contra uma malha IBGE.

A cobertura e a atualização são as da OSM. Não há garantia de que
todos os estabelecimentos reais estejam mapeados ou funcionando.

## Primeiro teste local

Execute dentro de back_end, com o ambiente virtual ativado:

```powershell
python -m py_compile services/osm_service.py scripts/importar_postos_osm.py
```

Teste mínimo da Overpass, sem MySQL:

```powershell
python scripts/importar_postos_osm.py --teste-conexao --tentativas 1
```

Esperado:

- status: ok
- etapa: teste_conexao
- mysql_consultado: false

Teste com contingência:

```powershell
python scripts/importar_postos_osm.py --teste-conexao --tentativas 2
```

## Consulta municipal sem banco

Após a conexão funcionar:

```powershell
python scripts/importar_postos_osm.py --joao-pessoa --somente-fonte --tentativas 2 --salvar-json relatorios/osm_fonte.json --relatorio relatorios/osm_fonte_teste.json
```

Confirme:

- status: ok
- municipio.codigo_ibge: 2507507
- municipio.osm_area_id preenchido
- total_lidos maior que zero
- mysql_consultado: false

Esse comando grava somente os arquivos locais solicitados.

## Configuração opcional da Overpass

No .env local:

```dotenv
OSM_OVERPASS_URLS=https://maps.vk.com/osm/tools/overpass/api/interpreter,https://ovp.dresel.systems/api-sa/interpreter
OSM_USER_AGENT=LitroDeOuro/1.1 (+https://github.com/odethemets/litro_de_ouro_app)
```

São aceitos somente os endpoints explícitos de `services/fontes_overpass.py`:
maps.vk.com, ovp.dresel.systems (região `api-sa`), overpass.private.coffee e os
legados overpass-api.de e maps.mail.ru, nos caminhos registrados.
Uma URL HTTPS arbitrária não é aceita. A configuração pode selecionar até três
entradas dessa lista; não habilita um domínio fora dela.

Sem configuração explícita, a ordem é VK global e Dresel América do Sul.
FOSSGIS permanece permitido para seleção explícita, sem integrar o fallback
rotineiro do aplicativo. A política e as capturas reais de 03/12/2026 estão em
[Eletropostos e fontes OSM](../docs/auditorias/2026-12-03-fontes/RELATORIO.md).
O CLI HTTP/1.1 `capturar_osm_local.py --contingencia`, usado pelo workflow,
tenta VK, Dresel e Private Coffee apenas nas falhas transitórias admitidas.

A variável antiga OSM_OVERPASS_URL continua sendo aceita como
endpoint principal quando OSM_OVERPASS_URLS não estiver definida.

A lista explícita define a ordem dos mirrors.

Há até três chamadas por operação, duas por padrão.
As novas tentativas respeitam backoff e Retry-After.
Se a espera superar --max-espera, a execução termina.
O importador não troca de mirror para contornar essa espera.

Falhas de TLS não desativam a verificação do certificado.

## Captura compartilhada para workflow — atualização de 01/12/2026

Entrada recomendada, dentro de `back_end` e com uma pasta de saída nova:

```powershell
.\venv\Scripts\python.exe -B scripts/capturar_fonte_osm.py --saida relatorios/osm-fonte-NOVA --tentativas 2 --max-espera 60
```

De outro diretório, utilize os caminhos absolutos do Python da venv e do script.
O comando não possui modo de aplicação ou consulta de banco. Reutiliza o serviço
de captura existente em `osm_service.py`, orquestrado por `operacao_osm.py`.
O validador municipal foi extraído para `validacao_fonte_osm.py` e também é usado
pelo diagnóstico `capturar_osm_local.py`; não há uma cópia nova desse validador.

Conexão/TLS: timeout de 10 s; leitura: 45 s no fluxo municipal, sem ampliar o
timeout anterior. São timeouts de conexão e inatividade de leitura, não garantia
de duração total sob um servidor que entregue bytes continuamente. Tamanho do
HTTP continua limitado a 4 MiB no serviço, e o validador de arquivo mantém seu
teto preexistente de 16 MiB, 5.000 elementos e os demais limites geográficos.

No máximo três tentativas. Repete somente timeout/conexão e HTTP
408/429/500/502/503/504. Não repete 400/403/406, erro TLS, JSON incompatível,
`remark`, município inválido ou JSON não finito. Esperas usam backoff de 30/60 s
e Retry-After validado. Valor superior a 300 s impede nova tentativa; não é
encurtado para contornar a instrução do servidor. `--max-espera` limita cada
espera; a quantidade de tentativas também é limitada. Redirecionamentos são
recusados e o proxy/configuração de confiança herdados são preservados.

Somente depois da validação completa são publicados `fonte.json`, seu SHA-256,
`manifesto.json` e `relatorio.json`. O hash identifica os bytes JSON arquivados,
não uma promessa de equivalência byte a byte com o corpo HTTP antes de interpretar
JSON. A data-base, captura e servidor são registrados. A execução usa pasta nova;
uma falha não sobrescreve fonte anterior nem autoriza escrita no banco.

A captura é separada de `revisar_osm.py` (preparação/comparação) e da operação
transacional de aplicação com backup. Prioridade manual, hashes, limites e
reconstrução do plano de aplicação continuam vigentes. Não há exclusão de postos
em resposta a uma captura falha ou vazia.

O diagnóstico HTTP/1.1/IPv6 antigo permanece disponível para inspecionar a
negociação de transporte; não é uma segunda implementação de captura agendada.

### Integração no GitHub

`.github/workflows/osm_fonte.yml` chama `capturar_fonte_osm.py`, após checkout,
instalação das dependências específicas e testes offline. O CLI publica
`sha256_fonte` em GITHUB_OUTPUT somente após a validação. O artefato preserva
`fonte.json`, `manifesto.json` e `relatorio.json`; as operações seguintes
consomem exatamente esses bytes e conferem seu hash. O workflow de captura
não recebe secrets de banco nem tem modo de aplicação.

A suíte `test_captura_overpass.py` agora testa o serviço compartilhado e o CLI,
em vez de extrair funções do YAML. Diagnósticos HTTP/1.1 permanecem separados.
Grupos de concorrência e barreiras de habilitação foram preservados. Alterar
os arquivos do workflow não habilita cron ou escrita por si só.

Pastas novas impedem colisão local no mesmo caminho, mas não coordenam máquinas
diferentes. Os grupos de concorrência dos workflows e a coordenação transacional
da aplicação continuam sendo os mecanismos relevantes; não se criou lock local
com pretensão de proteção distribuída.

Validação desta etapa: 11 testes novos de captura robusta, 20 de OSM batch,
13 do diagnóstico local, 21 de operação e 11 de revisão aprovados; Pyright sem
erros. HTTP e esperas foram simulados. Nenhuma fonte externa nova foi validada
por esta execução e nenhuma captura antiga é apresentada como nova.

## Dependências para consultar o banco

```powershell
python -m pip install -r requirements-osm.txt
```

Os modos --teste-conexao e --somente-fonte não precisam do MySQL.

## Conexão com o banco esperado

O importador tem conexão própria, sem iniciar o Flask.
Não modifica app/db.py.

Variáveis locais, preenchidas com os dados reais do seu serviço:

```dotenv
DB_HOST=HOST_DO_PROVEDOR
DB_PORT=PORTA_DO_PROVEDOR
DB_USER=USUARIO_DO_BANCO
DB_NAME=NOME_EXATO_DO_BANCO
DB_PASSWORD=SENHA_CONFIGURADA_LOCALMENTE
DB_SSL_CA=CAMINHO_LOCAL_DA_CA
```

Use host, porta, usuário e nome do banco efetivos do seu serviço.

Quando necessário, obtenha o certificado CA no painel do provedor e informe seu caminho
em DB_SSL_CA. Se a cadeia já for confiável no sistema, o caminho
pode ser omitido.

O importador verifica o certificado e o nome do servidor.
Não desative TLS para resolver erro de certificado.

Não publique senhas no Git nem envie seus valores no chat.

## Prévia com comparação no MySQL

Após salvar uma resposta municipal válida:

```powershell
python scripts/importar_postos_osm.py --arquivo relatorios/osm_fonte.json --dry-run --relatorio relatorios/osm_previa.json
```

A prévia executa consultas SELECT.
inseridos e vinculados devem permanecer em zero.

Arquivos JSON antigos sem área administrativa permitem apenas prévia.
Para aplicar uma carga, use o JSON obtido pelo modo --joao-pessoa.

## Aplicação real

Somente após revisar a prévia e decidir executar:

```powershell
python scripts/importar_postos_osm.py --arquivo relatorios/osm_fonte.json --aplicar --relatorio relatorios/osm_aplicacao.json
```

A aplicação insere novos postos com nome na mesma transação.
Não atualiza os registros existentes e não concede karma.

Uma prévia posterior deve reconhecer os identificadores inseridos.

Se houver falha de comunicação durante a confirmação do commit,
o resultado pode ficar indeterminado para o cliente. Confira o banco
antes de repetir a aplicação.

## GitHub Actions — configuração atual no TiDB

Os workflows estão em `.github/workflows/` na raiz:

- `osm_fonte.yml`: captura municipal e artefato, sem banco.
- `osm_sync.yml`: prévia opcional com conexão de leitura.
- `osm_operacao.yml`: preparação e aplicação controlada, com backup arquivado.
- `alertas.yml`: diagnóstico ou uma rodada limitada da fila de eventos.

As actions destes quatro arquivos estão fixadas em commits oficiais de versões
que usam Node.js 24. Isso não altera a versão Python do executor: continua 3.12.
O log de sucesso da Vercel é independente da execução destes workflows.

### Fonte e prévia OSM

Comece em Actions → Fonte OSM - Joao Pessoa - sem banco → Run workflow na main.
Esse fluxo não precisa de secrets de banco. Revise seu artefato e hash antes
de habilitar comparação com o banco.

Para comparação somente de leitura, o workflow `osm_sync.yml` espera os secrets:
`OSM_DB_HOST`, `OSM_DB_PORT`, `OSM_DB_USER`, `OSM_DB_PASSWORD`, `OSM_DB_NAME` e,
quando necessária para a cadeia TLS, `OSM_DB_CA_PEM`.

As variáveis são `OSM_BANCO_ESPERADO=litro_de_ouro`, `OSM_PREVIA_AGENDADA` e
`OSM_PREVIA_COM_BANCO`. As duas últimas podem ficar `false` durante a validação.
A execução manual pode capturar a fonte com comparar_banco desmarcado.
O cron existente é segunda-feira às 09:17 UTC, 06:17 em Fortaleza/João Pessoa;
pode sofrer atraso no GitHub e exige o workflow na branch padrão.

### Operação OSM

O workflow `osm_operacao.yml` usa os mesmos secrets de leitura. A aplicação
exige os secrets separados `OSM_WRITE_DB_HOST`, `OSM_WRITE_DB_PORT`,
`OSM_WRITE_DB_USER`, `OSM_WRITE_DB_PASSWORD`, `OSM_WRITE_DB_NAME` e a CA opcional
`OSM_WRITE_DB_CA_PEM`. Os usuários reais devem ter as permissões adequadas;
não são criados ou concedidos privilégios pelo workflow.

Mantenha `OSM_OPERACAO_AGENDADA=false` e `OSM_ESCRITA_AGENDADA=false` até concluir
a validação operacional. `OSM_MAX_NOVOS` e `OSM_MAX_METADADOS` mantêm defaults de
20 e 1000. Aplicação manual exige aplicar marcado; backup deve ser arquivado
antes da escrita. Não habilite escrita para simplesmente testar configuração.

### Alertas

Secrets: `ALERTAS_DATABASE_URL` e CA opcional `ALERTAS_DB_CA_PEM`.
Variáveis: `ALERTAS_BANCO_ESPERADO=litro_de_ouro` e `ALERTAS_AGENDADOS`.
O workflow mapeia o secret de conexão para DATABASE_URL somente na etapa do
executor. Instalação e testes anteriores não recebem esses secrets.

Run workflow com processar desmarcado é diagnóstico. Com processar marcado,
processa uma rodada limitada a 100 eventos. O cron é a cada 10 minutos, nos
minutos 7/17/27/37/47/57, e só processa com ALERTAS_AGENDADOS=true. O agendamento
do GitHub pode atrasar e não oferece garantia de execução nesse intervalo.

Nenhum secret ou variável foi criado por esta atualização de arquivos.
Configure os campos em Settings → Secrets and variables → Actions; não use
nomes antigos da Aiven como instrução para estes workflows do TiDB.

## Testes offline

```powershell
python -B -m unittest discover -s tests -p "test_osm_batch.py"
```

Esses testes usam HTTP e banco simulados.
Não consultam a Overpass nem gravam no MySQL real.

Cobrem:

- Consulta pela área administrativa.
- Validação do município.
- User-Agent e URLs.
- Retry-After e troca limitada de mirror.
- Validação TLS.
- Exclusão de candidatos sem nome.
- Reconhecimento de identificadores existentes.
- Ambiguidades no banco e no próprio lote.
- Prévia sem gravações.
- Rollback em falhas simuladas.
- Relatórios sem credenciais.

A conexão real com a Overpass e a prévia no seu banco precisam
ser confirmadas pelos testes locais.

## Reutilização explícita de fonte arquivada

A operação controlada aceita opcionalmente fonte_run_id, fonte_artefato_id e
fonte_sha256. Os três campos juntos selecionam uma captura conferida do mesmo
repositório/main, sem nova chamada Overpass. Município, data, manifesto e bytes
continuam validados. Sem esses campos, mantém a captura nova. Consulte
[operacao_osm_fonte_arquivada.md](../docs/operacao_osm_fonte_arquivada.md) para
referência conferida e as barreiras de aplicação que continuam obrigatórias.
