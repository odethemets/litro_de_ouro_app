# Litro de Ouro — correções e validação local

> Registro da etapa anterior. Idempotência, paginação e retenção foram
> implementadas e verificadas na etapa seguinte, que recebeu autorização para
> commit/push: [relatório atual](../2026-12-02-idempotencia-paginacao-retencao/RELATORIO.md).
> Os estados “local” e “pendente” abaixo descrevem a data desta etapa histórica.
> Logs intermediários e cópias de export permanecem locais; apenas evidências
> finais selecionadas acompanham a publicação.

Referência: **02/12/2026**, America/Fortaleza. Pedido: corrigir as pendências para
deixar o aplicativo funcionando; o usuário escolheu **ambiente local isolado**.
Não houve alteração de dados reais, exclusão real de conta, migração, deploy,
push, edição de secrets ou mudança de cron nesta execução.

## Base e preservação

Base local `3dc3c42c68941e4a8eed97433449d4521d3cf4c4`, que incorpora a main remota
`56d2cdafdba3ac8c83ed098bd073a5806dadba13` observada no início. A CI remota desse
SHA já estava aprovada. As antigas falhas gerais de tipos foram resolvidas pela
conciliação anterior; não foram reimplementadas sobre a versão antiga.

Preservados o checklist modificado pelo usuário, `docs/conciliacao` e os logs
locais existentes. `ci-anterior/` guarda cópia dos resultados anteriores antes
da execução do runner oficial, que usa `back_end/relatorios/ci`. Não foi feito
reset, descarte, add ou commit.

## Correções implementadas

| Problema confirmado | Correção | Arquivos principais |
| --- | --- | --- |
| Exclusão removia votos por cascata, deixando confiança e Karma dos autores inconsistentes | Remove os efeitos dos votos na mesma transação, compensando o total efetivamente lançado no histórico; falha final reverte tudo | `back_end/services/exclusao_conta.py`, `app/rotas/conta.py`, `app/rotas/votos.py` |
| Administrador recebia/perdia Karma por avaliações | Regra central impede novos pontos administrativos também por votos; estorno interno só desfaz crédito real anterior | `back_end/services/atividade_alertas.py` |
| Build podia compilar HTTP local e abrir tela branca em produção | Wrapper carrega o mesmo perfil de produção do Expo, valida primeiro e passa o ambiente validado ao export. Vercel usa esse mesmo comando | `front_end/scripts/export-web.cjs`, `package.json`, `vercel.json` |
| Tiles saíam sem Referer no iframe opaco | Web usa Leaflet local e inicializador gerado do HTML comum, diretamente no navegador; mantém o mapa nativo e dispensa scripts de CDN na web | `MapaLeaflet.web.tsx`, `mapaHtml.ts`, `mapaRuntime.gerado.*`, `scripts/gerar-mapa-web.cjs` |
| Mudança de tamanho podia deixar o mapa descentrado | ResizeObserver acompanha o tamanho real do contêiner após o layout responsivo | `MapaLeaflet.web.tsx` |
| Favoritos com informação contraditória | Texto informa que os postos são acompanhados na conta | `screens/Configuracoes/index.tsx` |
| Lint amplo falhava em CJS | Global Node configurado apenas para scripts/testes CJS; removidas 18 declarações locais redundantes | `eslint.config.js`, comentários iniciais dos testes |

O estorno usa origens únicas `exclusao-voto:<id>` e a soma dos lançamentos do
voto, inclusive trocas. Não presume crédito de Karma onde não houve. A rota de
votos bloqueia autor e eleitor em ordem estável; a exclusão bloqueia a conta e
os autores afetados. Nenhuma conversão histórica ou correção de saldos reais foi
executada. Administradores com saldo histórico não têm esse saldo zerado em massa.

## Resultados executados

| Checagem | Resultado | Evidência |
| --- | --- | --- |
| Runner backend oficial, offline | **52 arquivos aprovados: 767 casos unittest em 50 suítes e 2 scripts de assertivas** | `backend-execucao.log`, `backend-resultados.json` |
| Nova suíte de exclusão, repetição final | **9 aprovados**, incluídos no total acima | `exclusao-final.log` |
| Frontend completo | **304 aprovados**, zero falhas/skips | `frontend-final.log` |
| Novos casos de build e runtime compartilhado | **5 aprovados**, incluídos nos 304; repetição final aprovada | `mapa-build-final.log` |
| Pyright backend | **0 erros e 0 avisos**, 154 arquivos | `pyright.json` |
| TypeScript frontend | Exit 0 | `typescript-aprovado.log` |
| ESLint amplo com max-warnings=0 | Exit 0, **sem erros/avisos** | `lint-aprovado.log` |
| Export padrão `npm run vercel-build` | Exit 0, gerou `front_end/dist` sem override manual de API | `build-padrao.log` |

A suíte de exclusão usa rotas Flask, JWT, SQL e histórico reais sobre SQLite
descartável com chaves/cascatas. Cobre positivo, negativo, trocas, vários autores,
senha errada, falha/rollback, admin e estorno após promoção. O adaptador remove
FOR UPDATE: **não comprova concorrência InnoDB/TiDB**. Deadlocks/falhas continuam
devendo abortar a operação, sem sucesso presumido ou repetição automática.

Os logs de tentativas intermediárias foram preservados. O TypeScript detectou
imports CSS sem declaração e um uso de API antiga de estilos no componente novo;
ambos corrigidos antes da checagem final. O lint amplo inicialmente mostrou
declarações redundantes; foram removidas, sem desabilitar regras do aplicativo.
Não somar reexecuções aos totais.

## Navegador local

- API e tiles fictícios em loopback; nenhum banco ou conta real utilizado.
- Antes: servidor local registrou 12 requisições de tiles **sem Referer**.
- Depois: registrou 84 requisições acumuladas, com **Referer presente**, e o mapa
  exibiu tiles fictícios, marcador de preço e atribuição. Número é contador do
  diagnóstico, não métrica de usuários nem prova de requisições ao OSM.
- Zoom permaneceu na página. Viewport 390×844 exibiu mapa, marcador centralizado
  após resize e navegação móvel; layout desktop também observado.
- O export de produção abriu a tela Entrada no servidor local **sem tela branca
  e sem erros de console**. Não foi feito login/consulta de negócio remoto nesse export.
- Nenhuma permissão de GPS/microfone/câmera concedida. Ausência de GPS foi exibida
  sem inventar distâncias. Viewport restaurado ao terminar.

O inicializador web é gerado do script do HTML nativo, com configuração passada
separadamente. Não contém uma segunda implementação manual nem eval no runtime.
O teste verifica correspondência com a fonte comum, inicialização e descarte.
Os estilos compartilhados são extraídos sem aplicar regras globais de body/html
ao restante do app. O Leaflet instalado é carregado somente no efeito da versão
web; importação não acessa window/document no servidor.

A ausência de Referer foi confirmada localmente; não se afirma que seja a única
causa possível dos 403 externos. Tiles reais e aparelho físico continuam pendentes.
Referência: [política de tiles do OSM](https://operations.osmfoundation.org/policies/tiles/).

## Configuração e operação

Criado nesta máquina `front_end/.env.production.local`, ignorado pelo Git, somente
com a API HTTPS pública já usada pela CI. `.env.local` de desenvolvimento foi
preservado. Modelo reproduzível: `.env.production.example`. Não há credencial no
perfil novo. Variáveis do processo continuam tendo precedência.

O comando padrão valida o perfil **antes de gerar o bundle**. HTTP, URL com
credenciais e destinos locais de produção são recusados. Uma URL que passa na
validação sintática não comprova disponibilidade do provedor. A tentativa de
leitura pública `/health/live` expirou aos 20 s neste ambiente; não foi aumentada
como solução, nem tomada como prova de indisponibilidade mundial ou do Render.

Para reproduzir, em `front_end`: `node --test tests/*.test.cjs`,
`npx tsc --noEmit`, `npx eslint . --no-cache --max-warnings 0` e
`npm run vercel-build`. No backend, `venv/Scripts/python.exe -B scripts/testar_ci.py`
e `venv/Scripts/pyright.exe`. Os testes de hardlink exigiram o executor fora da
sandbox Windows; todos os dados eram simulados/descartáveis.

## O que ainda impede afirmar 100%

| Item | Estado e próxima verificação |
| --- | --- |
| Publicação/implantação | Correções desta execução ainda locais. Revisar diff e publicar código/arquivos gerados; conferir os commits efetivamente implantados em Render/Vercel e repetir CI. Não há novo SHA publicado pelo agente |
| Banco real | Nenhuma migração necessária para estas correções, mas transações/concorrência precisam de ensaio em homologação MySQL/TiDB antes de abrir o fluxo de exclusão ao público |
| Provedores/aparelhos | Microfone, GPS, foto, e-mail, Gemini, Dropbox e Safari/Android reais não são validados por simulação ou viewport; usar checklist existente |
| OSM/agenda | A aplicação real anterior e a CI já têm evidências. Não reaplicadas, nem cron alterado aqui. A evidência do próximo disparo schedule é uma verificação operacional futura |
| Idempotência durável | Continua havendo cooldown e estado incerto na perda de confirmação; nenhuma nova chave persistente/migração foi introduzida. Conferir estado antes de repetir |
| Retenção/recuperação | Prazo de retenção/limpeza de imagens e backups e ensaio completo de restauração continuam decisões e verificações operacionais; não foram inventados prazos ou apagados arquivos externos |
| Paginação | Limites atuais de notificações/Karma continuam existentes; paginação adicional não foi implementada nesta execução |

Os itens externos não foram marcados como concluídos. “Todos os testes locais
aprovados” descreve as evidências acima, não homologação integral ou garantia de
ausência de defeitos. O checklist manual foi preservado com referência a este
relatório; suas caixas físicas/externas continuam pendentes.

Documentação técnica consultada: [Expo 58/Metro CSS](https://docs.expo.dev/versions/v58.0.0/config/metro/)
e [perfis de ambiente Expo](https://docs.expo.dev/guides/environment-variables/).
