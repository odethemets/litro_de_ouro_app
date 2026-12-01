# Litro de Ouro — relatório dos blocos 5 a 8

Referência: **01/12/2026**, America/Fortaleza. Entrega de testes informada:
01/12/2026; apresentação geral: 09/12/2026. Não representam aceite ou publicação.

## Resultado e versão

Blocos 5, 6 e 7 implementados, testados e documentados localmente. Bloco 8 com
regressão/documentação executadas, com ressalvas de tipos gerais, configuração
do export, imagens do mapa e testes físicos/integrados pendentes.

A conferência final, somente leitura na API de branches do GitHub, confirmou
`main` em **ca2c2fa8bd6f67484dabf70d3e24c91fa7ad1205**:
[commit publicado — ajustes importantes](https://github.com/odethemets/litro_de_ouro_app/commit/ca2c2fa8bd6f67484dabf70d3e24c91fa7ad1205).
HEAD e origin/main locais também apontam para esse SHA. O código/testes dos
blocos 5 a 8 não têm diferenças locais contra ele: estão incluídos nesse commit.

Durante a conclusão do relatório, o repositório avançou do SHA inicial
9948d6297424857453e0782eb5b4cddc6350c39a para esse novo commit, por ação externa
a esta execução. **O agente não executou commit, push ou deploy.** Publicado na
main significa versionado no GitHub, não implantação confirmada em produção.
O relatório consolidado, a matriz, o JSON final/status e três atualizações de
documentação descritas no estado final ainda estão locais.

Alterações anteriores do usuário foram preservadas. Nenhum workflow, secret ou
configuração externa foi alterado. Nos blocos 5 a 8 não houve consulta/escrita
em banco real, migração, seed, importação, conversão histórica ou processamento
real da fila. A carga anterior das 12 estações não foi repetida.

## Bloco 5 — datas, UTC e serialização

**Problema confirmado:** sessão padrão UTC-3, INSERT de preço com NOW e suposição
UTC-3 no frontend para datas sem offset. Não havia distinção suficiente entre
instantes comprovados e relógios históricos ambíguos.

**Solução:** novas sessões UTC; preços com UTC_TIMESTAMP; serializador comum
exige proveniência para acrescentar Z. DATETIME consciente é convertido para UTC
ingênuo antes do driver, com teste do conversor real PyMySQL. Evento UTC vinculado
ao registro é a âncora de publicação no catálogo, histórico/atividade e cooldown.
`data_original` preserva o armazenado, `data_instante` é adicional e pode ser nulo.
Frontend converte somente instantes explícitos para Fortaleza, sem dependência
implícita do fuso da máquina. ANP conserva datas civis e períodos.

**Arquivos:** `back_end/services/datas.py`, `database.py`, `precos_lote.py`,
`catalogo_postos.py`; `back_end/app/rotas/postos.py`, `atividade.py`,
`participacao.py`, `servicos.py`; `front_end/src/services/datas.ts`,
`catalogoPostos.ts`, `participacao.ts`, `alertas.ts`, `karma.ts`; fixtures e testes
de catálogo/médias/integração ajustados junto ao contrato.

**Testes:** 7 Python e 6 frontend temporais aprovados. Incluem offset, UTC,
passagem de dia, civil, ausente/inválido, legado e processos com TZ diferentes.
No navegador, fixture `2026-12-01T12:00:00Z` apareceu como `01/12/2026, 09:00:00`.
Blocos 3 e 4 reexercitados: 16 cenários SQL e 14 de disponibilidade aprovados.

**Limites:** não se inferiu nem converteu o fuso histórico. Último preço continua
`data_registro DESC, id DESC`; a ordem de dados mistos e fallback de cooldown sem
evento mantêm a limitação histórica. Publicação futura precisa revisar workers
antigos. Política completa: [datas_utc.md](datas_utc.md).

## Bloco 6 — captura OSM robusta no Python

**Problema confirmado:** timeout único no transporte e repetição de algumas
respostas permanentemente incompatíveis; workflow ainda duplica captura/validação.
Timeout/proxy anteriores não comprovaram bloqueio do runner nem falha mundial.

**Solução:** reutilizar `osm_service.py`, com conexão/TLS de 10 s e leitura de
45 s, certificados/hostname verificados e proxy herdado. Lista explícita aprovada
em `fontes_overpass.py`: overpass-api.de, overpass.private.coffee e maps.mail.ru,
nos caminhos registrados. URLs arbitrárias e redirects recusados. Até 3 tentativas,
2 por padrão; repetição somente de timeout/conexão e HTTP 408/429/500/502/503/504.
Sem repetição de TLS, 400/403/406, JSON incompatível/NaN, remark ou município inválido.
Backoff/Retry-After validados e limitados, sem encurtar espera para contornar servidor.

Validador municipal extraído e compartilhado com diagnóstico existente. Captura
orquestrada em pasta nova; só depois da validação grava fonte.json, manifesto e
relatório com data/hash. Hash identifica os bytes JSON arquivados. Falha preserva
fonte anterior e não vira fonte vazia válida ou autorização de banco. Limites HTTP
de 4 MiB e de arquivo de 16 MiB mantidos, assim como prioridade manual e modos de
prévia/aplicação. Pasta nova não é lock distribuído; concorrência de workflow e
transações continuam necessárias.

**Arquivos:** em `back_end`, `services/osm_service.py`, `transporte_overpass.py`,
`validacao_fonte_osm.py`, `operacao_osm.py`, `scripts/capturar_fonte_osm.py`,
`capturar_osm_local.py`, testes e `AUTOMACAO_OSM.md`.

**Testes:** 11 robustos novos, 20 batch, 13 diagnóstico local, 21 operação e
11 revisão aprovados, com HTTP/esperas simulados. Cobrem sucesso, 429, 503 seguido
de sucesso, timeout/esgotamento, falhas permanentes, preservação da fonte e TLS.
Dois casos bbox foram executados via unittest: execução direta daquele arquivo
não descobria suas classes. Não se contabilizou execução vazia como dois testes.

Comando recomendado (cwd `back_end`, saída nova):

```bash
python -B scripts/capturar_fonte_osm.py --saida relatorios/osm-fonte-NOVA --tentativas 2 --max-espera 60
```

**Limites:** não se ampliou timeout como solução comprovada. Timeout de leitura
mede inatividade, não duração total com entrega contínua de bytes. Nenhuma fonte
externa nova validada, nem fonte antiga apresentada como nova. Duplicação inline
do workflow **continua pendente**. Detalhes: [AUTOMACAO_OSM.md](../back_end/AUTOMACAO_OSM.md).

## Bloco 7 — entradas, configuração e legados

**Problema confirmado:** migrador da raiz duplicava implementação e calculava
caminho fora do projeto; entrada legada de alertas também duplicava processamento.
Diagnóstico não discriminava suficientemente os nomes ausentes/inválidos.

**Solução:** raiz encaminha à implementação oficial de `back_end/scripts`, mantém
argv/exit code e não executa migração ao importar. `processar_alertas.py` encaminha
à rodada oficial. Diagnóstico permanece separado em `executar_alertas.py`, sem
flag de processamento. `DatabaseConfigError.variaveis` informa nomes controlados,
propagados em `variaveis_configuracao`, sem valores privados. Banco esperado e
TLS preservados. `requirements-alertas.txt` conferido e mantido, sem substituir
pelo requirements completo. Exemplos operacionais usam placeholders.

**Arquivos:** `migrar_banco.py`, `back_end/scripts/processar_alertas.py`,
`back_end/services/database.py`, `executor_alertas.py`, testes de entradas e docs.

**Testes:** 6 novos + 9 CLI + 5 configuração + 7 agendados + 17 executor =
**44 aprovados**, com dependências/conexões simuladas: args/exit, importação sem
ação, outro cwd, diagnóstico sem rodada e nomes sem segredo. Varredura limitada
de padrões em arquivos versionados não encontrou candidato; não é auditoria
integral de segredos/histórico.

**Limites:** não houve diagnóstico real da fila, rodada, agenda ou migração.
Configurações externas pendentes. Guia: [entradas_operacionais.md](entradas_operacionais.md).

## Bloco 8 — regressão final

### Checagens executadas

| Checagem | Resultado | Evidência |
| --- | --- | --- |
| Backend, processos isolados por arquivo | 48 suítes unittest, **742 casos aprovados**, e 2 scripts de assertivas aprovados | resultado-final.json e logs por arquivo |
| Frontend Node | **299 aprovados**, 0 falhas/skips | frontend-testes-final.log |
| TypeScript | Aprovado, exit 0 | typescript.log |
| Expo lint | Aprovado, exit 0 | lint.log |
| Export web | `front_end/dist` gerado, exit 0 | build-web.log |
| Pyright do recorte alterado | 0 erros/avisos | pyright-alterados-final.log; pyright-interface-local.log |
| Pyright geral backend | **95 erros**, 0 avisos; não aprovado | pyright-geral-final.log |

Logs em `C:\litro_de_ouro\back_end\relatorios\blocos5-8-20261201`.
Subconjuntos dos blocos estão incluídos nos totais, não somados novamente.
Suítes de infraestrutura (23) e transferência (27) falharam inicialmente por
hardlink impedido pela sandbox, foram repetidas fora dessa restrição e passaram,
sem banco real. Logs originais preservados. Loaders frontend de fixtures foram
ajustados para importar o helper real de datas; repetição completa aprovada.

Os 95 erros gerais estão em nove arquivos de `back_end/tests`:
`integracao_participacao.py`, `test_auditar_cargas_seed.py`, `test_captura_overpass.py`,
`test_executor_alertas.py`, `test_prever_osm_github.py`, `test_revisar_osm.py`,
`test_solicitacoes_servico.py`, `test_transferencia_tidb.py`, `transferencia_tidb.py`.
Incluem opcionais e inferência de tipos de fixtures; não foram suprimidos.

Correção adicional pertinente à foto: `services/dropbox_services.py` trata retorno
opcional antes de acessar `.url` e registra erro do SDK somente por tipo. Três
testes simulados aprovados; não houve upload real nem mudança de política de foto.

### Fluxos solicitados

| Fluxo | Verificação | Limite |
| --- | --- | --- |
| Lote/foto | Testes de revisão de vários produtos, uma chamada, duplicidade, erro/409, admin e backend aprovados | Foto/GPS e confirmação autenticada não ensaiados em dispositivo |
| E-mail/senha | Regressão de conta e feedback visual aprovados; senha errada retorna **403** na rota atual | 401 autenticado continua rejeitando a sessão correspondente; segurança não afrouxada |
| Notificações | Autorização/token na marcação aprovados; correção anterior preservada | Confirmação anterior do usuário não equivale a novo teste em produção |
| Mapa/links | Testes zoom/links aprovados; clique zoom e Feed/Mapa observados | Tiles retornaram 403 no navegador local |
| Voz/busca/sessão | Cancelamento, logout, troca de conta, tardio e erro estruturado aprovados em simulação | Sem microfone físico ou serviço externo |
| Catálogo/disponibilidade | Regressão de SQL, últimos preços e ofertas aprovada | Fixtures/mocks; integração TiDB anterior não reapresentada como nova |

### Navegador local

O export abriu no servidor local, mas a aplicação não inicializou porque a
configuração local tinha API HTTP, recusada pela proteção HTTPS de produção.
O build compilou, porém seu runtime configurado **não foi aprovado**. `.env` e
proteção preservados. Configuração correta e teste do export continuam pendentes.

Inspeção prosseguiu em desenvolvimento com API fictícia exclusiva de loopback
(`tests/servidor_interface_local.py`), sem banco/contas reais. Viewports medidos
**1280×800** e **390×844**, documento com a mesma largura em ambos. Observados
entrada/login, Feed/Mapa, catálogo, filtros gasolina/etanol, horário UTC→Fortaleza
e tratamento de GPS indisponível. Visitante na busca autenticada foi para login.
Nenhuma permissão de GPS/microfone/câmera concedida; viewport restaurado ao fim.

Tiles exibiram 403/aviso de bloqueio; não houve contorno. Isso não prova falha
mundial do Overpass: tiles e API Overpass são distintos. Aprovação completa do
mapa permanece pendente. Nenhuma conta/preço/notificação foi criada em produção.
Não houve teste físico nem de produção nesta etapa.

## Documentação e rastreabilidade

[REQUISITOS_E_TESTES_2026-12-01.md](REQUISITOS_E_TESTES_2026-12-01.md) consolida
RF/RNF, regras, casos de uso/teste, matriz, estados e defeitos. Não foi localizado
catálogo formal RF/RNF/RN/CU/CT nos Markdown versionados pesquisados; IDs anteriores
não foram inventados ou renumerados. Associação aos IDs acadêmicos depende do
documento original. Não localizado gerador DOCX/PDF no projeto: entrega Markdown.
O relatório antigo recebeu referência a esta validação, sem reescrever evidência
histórica. Instruções web atualizadas em `front_end/README.md`.

## Checklist no celular — pendente

Usar navegador web em homologação/dados de teste. Não criar dados em produção
para este ensaio.

1. Entrar, recarregar e marcar notificação existente como lida, mantendo sessão.
   Não processar fila para produzir um aviso artificial.
2. Lote/foto: dois produtos do mesmo posto, aplicar reconhecidos, revisar todos,
   confirmar uma vez e tentar toque duplo. Conferir apenas uma operação; em falha
   de rede, verificar estado antes de repetir (não há idempotência durável).
3. Troca de e-mail com senha errada: mensagem visual, e-mail intacto e sessão
   válida preservada para o 403. Não esconder 401 real de sessão expirada.
4. Mapa +/− e Feed/Mapa: sem recarregar/navegação externa; tiles reais carregados;
   conferir GPS negado/permitido e precisão.
5. Voz: cancelar; depois logout/troca de conta antes da resposta. Tardio não pode
   aparecer na nova sessão. Repetir nos aparelhos/navegadores reais disponíveis.
6. Datas: comparar instante conhecido perto de meia-noite UTC entre telas;
   conferir ANP sem deslocar a data civil. Viewport não comprova Safari/microfone/GPS.

## PENDÊNCIAS PARA FAZER NO GITHUB

Nada abaixo foi executado ou editado nesta entrega.

| Arquivo/configuração | Motivo e integração esperada | Como conferir depois |
| --- | --- | --- |
| Documentação final ainda local | Código/testes já constam em ca2c2fa; restam o relatório/matriz/JSON/status e três atualizações de docs. Revisar diff/arquivos novos preservando trabalho anterior | Registrar SHA que vier a incluir esses arquivos; verificar CI no SHA do código e manter resultados locais distintos dos do runner |
| `.github/workflows/osm_fonte.yml` | Substituir inline por checkout, setup Python, `pip install -r back_end/requirements-osm.txt` e CLI acima com cwd back_end/saída nova. Checkout exige `contents: read` (permissions atual vazio); manter persist-credentials=false | Execução manual só de captura: TLS, município, data-base, relatório sem banco, arquivos/hash válidos |
| Outputs/upload OSM | Manter id captura, sha256_fonte em GITHUB_OUTPUT, nome artefato_fonte e upload da pasta validada; falha não publica fonte válida | Baixar fonte.json, recalcular SHA-256 e comparar output/manifesto; consumidor usa mesmos bytes |
| Concorrência/consumidor OSM | Preservar grupos e limites/revisão/backup da operação em osm_operacao.yml; CLI não substitui coordenação transacional | Conferir que execuções não aplicam em conflito; sem habilitar escrita ou alterar cron para comprovar captura |
| `.github/workflows/alertas.yml` | Já usa requirements-alertas e rodar_alertas_agendados. Conferir secrets existentes ALERTAS_DATABASE_URL/ALERTAS_DB_CA_PEM, vars ALERTAS_BANCO_ESPERADO/ALERTAS_AGENDADOS e mapeamento para DATABASE_URL | Manual com processar=false: diagnóstico/TLS/banco esperado, nomes ausentes sem valores. Sem mudar agenda ou processar fila |
| Checks/artefatos | Incluir novos testes temporais/OSM/entradas, Node/tsc/lint/export; alinhar Python isolado; Pyright geral ainda pendente | CI com contagens e exit codes no SHA publicado, logs sem credenciais; não marcar geral verde com 95 erros |

### Configurações externas fora do GitHub

| Ambiente | Pendente | Verificação posterior |
| --- | --- | --- |
| Frontend/hospedagem | EXPO_PUBLIC_API_URL HTTPS da API correta no processo de build, CORS/origem, rebuild futuro | Export sem tela branca; GET e login de homologação sem CORS; sem segredos no bundle |
| Backend/worker/Render/TiDB | Responsável conferir destino esperado, TLS/CA, variáveis e revisão UTC antes de publicação | Diagnóstico somente leitura, sem revelar valores; não alterados aqui |
| Ambiente gerenciado anterior | Rascunho de domínios exigia publicação; salvar não aplicava. Windows desta execução não confirmou revisão/política daquele runtime | Se reutilizado, responsável revisa/publica e confere política efetiva antes da fonte externa |
| Overpass | Nova captura municipal real ainda não validada | Captura só de fonte com data/hash/limites; sem reaproveitar antiga como nova |
| Tiles | 403 local; verificar URL/configuração/política do provedor no ambiente pretendido, sem contornar bloqueio | Imagens reais com atribuição/uso permitido em desktop/celular; não confundir com Overpass |
| Homologação/aparelhos | E2E autenticado, foto, GPS, microfone e escrita em dados de teste | Checklist com aparelho/navegador, resultado e evidência; produção não ensaiada |

## Estado final do Git

Branch `main`, HEAD e main remota em ca2c2fa8bd6f67484dabf70d3e24c91fa7ad1205.
Código/testes sem diff contra HEAD. Restam **3 arquivos modificados**:
`back_end/AUTOMACAO_OSM.md`, `docs/RELATORIO_RECEBIDO_2026-11-13.md`,
`front_end/README.md`; e **4 novos**: este relatório, a matriz, `resultado-final.json`
e `git-status-final.txt`. Índice sem alterações; workflows sem diff.
O agente não executou add/commit/push/deploy. Retrato detalhado em
`back_end/relatorios/blocos5-8-20261201/git-status-final.txt`; contagens em
`resultado-final.json`. Esses sete arquivos finais ainda não estão no SHA remoto.
