# Guia de uso e manutenção do Litro de Ouro

Este guia orienta quem administra os cadastros, acompanha o funcionamento e
publica correções do aplicativo. Os procedimentos usam o projeto em
`C:\litro_de_ouro`. As informações operacionais foram conferidas em 03/12/2026;
contagens, versões implantadas e estados de serviços devem ser consultados
novamente antes de cada intervenção.

## 1. Componentes e responsabilidades

| Componente | Onde acompanhar | Para que serve |
| --- | --- | --- |
| Código e automações | [GitHub do projeto](https://github.com/odethemets/litro_de_ouro_app) | Histórico, CI, fontes OSM, alertas e retenção manual |
| API | Render, serviço `litro_de_ouro_app` | Login, catálogo, preços, serviços, fotos e regras administrativas |
| Aplicativo web | Vercel, projeto `litro_de_ouro_app-front_end` | Interface Expo exportada para web |
| Banco | TiDB, banco `litro_de_ouro` | Dados persistentes e controle de migrações |
| Fotos | Dropbox, aplicativo `LitroDeOuroFotos` | Evidências privadas de serviços e fotos públicas de totens |
| Leitura de foto e voz | Integração de IA configurada no backend | Extrair uma prévia para revisão; não confirmar preços automaticamente |

O cadastro do local, a oferta de um produto e um preço observado são informações
distintas. Importar uma estação não autoriza publicar sua tarifa como preço de
usuário. A origem e a data de cada informação devem continuar identificáveis.

## 2. Rotina de acompanhamento

**Ao iniciar uma manutenção:**

1. Consulte `git status --short` e `git log -3 --oneline`. Preserve arquivos e
   alterações locais existentes. Confirme a branch e o SHA remoto da `main`.
2. Abra a API em `/health/live` e `/health/ready`. O primeiro verifica o processo;
   o segundo verifica a prontidão necessária para atender requisições.
3. Consulte `/postos?combustiveis=recarga_eletrica&referencia=recarga_eletrica`.
   Confira identidade, unidade kWh e ofertas, sem esperar preços onde não houve
   observação registrada.
4. No GitHub Actions, confira a CI do SHA publicado e as execuções recentes de
   OSM e alertas. Leia a etapa que falhou e o relatório antes de repetir um job.
5. Compare o SHA da `main` com os SHAs implantados no Render e na Vercel.
   Um push bem-sucedido não comprova que o backend foi atualizado.

**Semanalmente:** confira a execução OSM agendada, as ambiguidades exportadas,
as falhas dos alertas e o espaço utilizado no Dropbox. **Antes de operações de
limpeza ou migração:** confira backup e possibilidade de recuperação.

A instância gratuita do Render pode entrar em repouso e atrasar a primeira
resposta. Registre esse comportamento e confira o estado do serviço; aumentar
timeouts ou contratar um plano não substitui o diagnóstico.

## 3. Uso administrativo

Entre com uma conta já incluída em `ADMIN_USUARIO_IDS`. A API é responsável
pela autorização: esconder ou mostrar um botão no navegador não concede acesso.
Não altere o código para transformar contas comuns em administradoras.

| Atividade | Procedimento |
| --- | --- |
| Preços administrativos | Confira `/precos/permissoes`. O perfil administrativo previsto opera sem exigir GPS e sem ganhar Karma por preço. Revise local, combustível, unidade e valor antes de enviar. |
| Foto ou voz | Confira a prévia extraída e corrija o que não corresponde à evidência. Reconhecimento não equivale a confirmação de cadastro. |
| Oferta de combustível ou recarga | Confirme a oferta separadamente do preço. Ausência de tag externa não significa produto indisponível. |
| Serviços | Revise a solicitação e a evidência privada, confirme a estação e registre a decisão no fluxo administrativo. |
| Importação ANP | Prepare a fonte e revise a prévia de correspondências. Média regional não vira preço observado de um estabelecimento. |
| Conta ou sessão | Use os fluxos de conta existentes. Nunca envie senha, JWT, chave de API ou código OAuth pelo relatório de manutenção. |

Se o envio de preço perder a confirmação, consulte o recibo com a mesma conta
e a mesma chave de idempotência. Não crie outra chave para reenviar a mesma
operação incerta. O aplicativo conserva o rascunho para recuperação. Os detalhes
estão no [procedimento de idempotência, paginação e retenção](OPERACAO_IDEMPOTENCIA_PAGINACAO_RETENCAO.md).

## 4. Ambiente local e testes

Os testes automatizados devem usar ambiente isolado. Iniciar `run.py` carrega
o `.env` local: confira o destino do banco antes de iniciar a API. Não copie as
credenciais de produção para um ambiente de demonstração e não execute testes
de gravação contra dados reais.

No PowerShell, dentro de `C:\litro_de_ouro\back_end`:

```powershell
.\venv\Scripts\python.exe -B scripts/testar_ci.py --saida relatorios/ci-MANUTENCAO-NOVA
.\venv\Scripts\pyright.exe
```

O primeiro comando executa as suítes offline em processos isolados; o diretório
de saída deve identificar a intervenção. A CI usa Python 3.12. Evite atualizar
bibliotecas apenas para eliminar avisos durante uma manutenção sem relação com
dependências.

Dentro de `C:\litro_de_ouro\front_end`, os comandos usados na CI são:

```powershell
node --test tests/*.test.cjs
npm exec -- tsc --noEmit
npm run lint
npm run vercel-build
```

Configure `EXPO_PUBLIC_API_URL` para o destino correto. Na publicação web, use
API HTTPS. Para desenvolvimento isolado, inicie o backend com
`.\venv\Scripts\python.exe -B run.py` e a interface com `npm run web`, após
conferir as configurações locais. A porta padrão do backend é 5000 e pode ser
definida por `PORT`; mantenha a URL do frontend compatível com a porta escolhida.

Testes de câmera, microfone, permissões, posição e usabilidade em aparelho ficam
no [checklist de homologação](auditorias/2026-12-02-finalizacao/CHECKLIST_HOMOLOGACAO.md).
Não marque essas verificações como concluídas somente porque a CI passou.

## 5. Atualização de eletropostos e OSM

Um novo eletroposto precisa de nome, endereço real, coordenadas coerentes,
horário, tarifa publicada e dados do carregador. Acesso público e situação de
funcionamento devem ser compatíveis com o cadastro público. Não use o horário
da loja como horário de recarga sem publicação que estabeleça essa relação.

Antes de qualquer gravação:

1. Guarde a URL, a data da consulta e o SHA-256 dos bytes da fonte. Prefira o
   operador, o estabelecimento ou uma fonte oficial para resolver divergências.
2. Confira cidade, estado, endereço e coordenadas. Coordenadas escritas no campo
   de endereço não substituem logradouro e bairro.
3. Compare com todo o catálogo, inclusive registros antigos sem cidade/UF.
   Identificadores diferentes podem representar o mesmo local. Proximidade ou
   nome de rede sozinho não comprova identidade.
4. Se combinar fontes, registre a origem por campo. Não descarte uma ficha
   conflitante para aproveitar outra mais conveniente. Um novo formato exige
   parser e testes antes da prévia ou escrita.
5. Gere uma prévia nova, revise o destino, as decisões e o hash. A aplicação deve
   salvar backup antes de gravar e reconstruir o plano na transação.
6. Audite os registros e as ofertas e repita a prévia em modo leitura. Para a
   mesma fonte e estado, a repetição deve propor zero inserções adicionais.

Para as capturas de planilha, o caminho atual é
`scripts/importar_eletropostos_planilha.py`, com `--capturas`, `--env-file`,
`--admin-id`, `--banco` e `--plano`. Consulte `--help` antes de executar. As
capturas principal e complementar têm validade máxima de 48 horas; a prévia
aplicada tem validade de 24 horas. Não edite timestamps nem reutilize uma fonte
antiga como se fosse nova. O procedimento do seed original de 12 estações é
[separado](operacao_eletropostos.md); não o reaplique para completar a planilha.

**OSM no GitHub Actions:**

- `Fonte OSM - Joao Pessoa - sem banco`: captura e valida a fonte municipal.
- `OSM - operacao controlada`: comece com `aplicar=false`; revise fonte, banco,
  plano, ambiguidades e hashes. A aplicação depende das barreiras e do backup
  arquivado pelo próprio workflow.
- Agenda existente: segunda-feira, 06h17 de Fortaleza, condicionada às variáveis
  do workflow. Mantenha o cron e os flags existentes durante diagnósticos.
  Uma execução manual não comprova execução agendada.
- Os padrões atuais usam VK global e Dresel América do Sul. Uma falha de rede em
  um ambiente não comprova indisponibilidade mundial. Preserve TLS, limites,
  data-base, atribuição OSM e ODbL. Respeite recusas e `Retry-After`.

Veja o [guia OSM](GUIA_OSM_USO_E_MANUTENCAO.md) e o
[registro de fontes e pendências](auditorias/2026-12-03-fontes/RELATORIO.md).

O mapa oficial VAPT pode ser relacionado à captura com
`scripts/complementar_operador_vapt.py`. O endereço e o horário do operador têm
prioridade explícita somente após confirmar um vínculo único por nome distintivo,
rede compatível e posição até 60 m. Os valores originais ficam na proveniência;
isso não atualiza automaticamente registros já existentes. O parser limita a
captura a 48 horas e a data de geração do mapa a 30 dias, verificadas separadamente.

Para fichas arquivadas do diretório rotas.ninja, use
`scripts/complementar_rotas.py --capturas PASTA_PRINCIPAL --fichas PASTA_HTML --saida ARQUIVO_NOVO`.
O seletor trabalha sem rede ou banco, confere os bytes pelo hash e interpreta
somente o JSON publicado na ficha, sem executar JavaScript. Após a revisão,
o resultado pode ser incluído como `fontes-adicionais.json` na pasta da captura.
O importador concilia esse complemento com o Vatts e mantém a origem por campo.
Tarifas divergentes, identidades múltiplas, estação indisponível e acesso público
não confirmado bloqueiam a seleção. Texto “24h” com flag `open247=false` não
completa horário; tarifa secundária também não vira preço observado de usuário.

A API pública de revendedores da ANP pode apoiar a investigação de endereços
e CNPJs OSM. Confira a paginação, a data de obtenção, o sistema de coordenadas
e o campo de validação geográfica. Consulta recente não torna uma coordenada
antiga validada; ausência de CNPJ na resposta não comprova fechamento. Esses
dados não autorizam fundir objetos próximos ou escolher automaticamente o pino.

Para um pino manual comprovadamente incorreto, use a prévia de
`scripts/reconciliar_pino_eletroposto.py` e consulte `--help`. O procedimento
exige município e logradouro/número iguais, vínculo seguro com a fonte oficial,
hash da prévia e backup antes da aplicação. Altera somente coordenadas, preserva
o ID e recusa fonte já associada a outro registro. Não use o centro ou o zoom de
uma URL de mapa como coordenada do estabelecimento. Consulte o
[exemplo de revisão e correção](auditorias/2026-12-03-continuacao/RELATORIO.md).

## 6. Fotos, retenção e credenciais

O app Dropbox usa acesso à própria pasta e autenticação renovável. No Render,
os nomes principais são `DROPBOX_APP_KEY` e `DROPBOX_REFRESH_TOKEN`; o workflow
usa os nomes correspondentes com prefixo `RETENCAO_`. A conexão de retenção fica
em secret cifrado do GitHub Actions, sem aparecer no código. Não copie os
valores para guias, capturas de tela, issues ou commits.

No workflow `Retencao - previa e limpeza manual`, execute primeiro
`aplicar=false`. Confira os candidatos e as proteções de fotos pendentes,
datas desconhecidas e arquivos modificados. Só então aplique a limpeza
autorizada. A implementação limita cada execução a 25 imagens. Consulte
`/politica-retencao` e mantenha a política do backend e do executor coerente.

Recibos de preços são preservados até a exclusão da conta para impedir envios
duplicados tardios. Limpeza de fotos não autoriza apagar preços, votos ou contas.
Limpeza no Dropbox não comprova eliminação de cópias, versões ou backups em
outros serviços. Consulte o [procedimento de fotos e retenção](auditorias/2026-12-03-operacao/DROPBOX_RETENCAO.md).

Os workflows de alertas produzem avisos na central do aplicativo. O cron atual
tenta processar a fila nos minutos 7, 17, 27, 37, 47 e 57 de cada hora, conforme
o flag de ativação. Um job verde não comprova envio de e-mail ou push.

## 7. Publicação e recuperação

1. Revise somente os arquivos da intervenção e execute as verificações
   apropriadas. Confira `git diff --check`, o destino remoto e a branch.
2. Antes do commit, confira o índice com `git diff --cached --stat`. Não inclua
   `.env`, backups, capturas integrais, arquivos recebidos do usuário ou
   relatórios privados. Não use `git add .` como atalho.
3. Faça commit e push para a branch autorizada. Não force o histórico da `main`.
   Aguarde a CI do SHA enviado; corrija falhas antes de declarar a publicação.
4. Confira a Vercel e publique no Render o mesmo SHA quando houver alteração
   do backend. O auto-deploy do Render foi observado desativado após rollback;
   conferir a situação atual evita presumir uma implantação inexistente.
5. Confira o status Live, `/health/live`, `/health/ready` e as rotas afetadas.
   Registre SHA, IDs de implantação, resultados e limitações da verificação.

Se uma publicação falhar, preserve os logs e identifique a causa. Reverter a
implantação do aplicativo não desfaz uma migração nem uma carga de banco. Para
recuperar dados, use backup do escopo correto, um destino isolado e comparação
antes de qualquer restauração em produção. Backups parciais de uma carga não
substituem backup completo. O script `ensaiar_restauracao.py` tem pasta e nome
de ensaio fixos: revise esses destinos antes de reutilizá-lo, pois ele não é um
comando genérico de restauração de produção.

Se o relatório indicar `resultado_incerto`, `commit_incerto` ou
`aplicado_relatorio_pendente`, não repita a aplicação para obter uma resposta
verde. Reconcilie primeiro o estado persistido com consultas de leitura,
chaves externas, prévia e backup.

## 8. Diagnóstico rápido e registro da manutenção

| Sintoma | Primeira conferência |
| --- | --- |
| Site abre, API não responde | API configurada no frontend, repouso do Render, logs e saúde do backend |
| API viva, mas não pronta | Conexão/TLS, migrações, hash/estado do schema e dependências da prontidão |
| Conta recebe 401/403 | Sessão, versão do token, perfil e autorização do backend; não desative autenticação |
| Foto retorna erro de autorização | Credenciais renováveis, escopos do app existente e logs sem valores privados |
| Foto privada retorna 410 | Prazo e revisão da evidência conforme a política de retenção |
| OSM falha | Etapa, endpoint, HTTP, TLS, `Retry-After`, bytes e validade da fonte |
| Estação ou oferta duplicada | Chave externa e identidade física; interrompa nova carga antes de corrigir |
| Envio de preço fica incerto | Mesmo recibo e mesma chave de idempotência, sem reenviar com chave nova |
| Alertas não aparecem | Evento, fila, flag, última execução e conta destinatária, sem gerar eventos fictícios |

Ao encerrar, registre: problema, fonte ou evidência, arquivos alterados, backup,
prévia e hash, gravações efetivamente confirmadas, teste de repetição, CI, SHA
enviado, implantações e pendências justificadas. Cada pendência deve indicar o
que falta para uma decisão segura. Não declare o aplicativo integralmente
homologado enquanto houver verificações humanas ou dados sem confirmação.
