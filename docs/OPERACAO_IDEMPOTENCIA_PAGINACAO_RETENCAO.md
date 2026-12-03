# Operação: idempotência, paginação e retenção

Guia operacional atualizado em 03/12/2026 (America/Fortaleza). As evidências
atuais de banco, publicação, Dropbox e retenção estão no relatório abaixo.

> Atualização de 03/12/2026: migrações 007/008 aplicadas no TiDB após backup e
> ensaio de restauração; idempotência ativa e conferida no Render. A conexão da
> retenção foi configurada como secret cifrado no GitHub com autorização
> específica. A autorização Dropbox renovável foi concluída no plano gratuito,
> com fotos sintéticas e prévia de retenção conferidas.
> Ver [resultado operacional](auditorias/2026-12-03-operacao/RELATORIO.md) e
> [fotos/retenção](auditorias/2026-12-03-operacao/DROPBOX_RETENCAO.md).

## Publicação gradual

1. Implantar o código da main, mantendo `IDEMPOTENCIA_PRECOS_ATIVA` ausente ou
   `false`. Clientes e banco com as migrações 001 a 006 continuam funcionando.
2. No ambiente isolado MySQL/TiDB, revisar a prévia e aplicar as migrações novas
   com o executor existente. Ele confere destino, estrutura, ordem e hashes:

   ```powershell
   cd C:\litro_de_ouro\back_end
   .\venv\Scripts\python.exe -B scripts/migrar_banco.py --dry-run --banco NOME_EXATO --env-file CAMINHO_CONFIG --relatorio relatorios/migracoes-previa-nova.json
   .\venv\Scripts\python.exe -B scripts/migrar_banco.py --aplicar --banco NOME_EXATO --env-file CAMINHO_CONFIG --relatorio relatorios/migracoes-aplicacao-nova.json
   ```

   Substituir os marcadores pelo destino revisado. Não colocar credenciais no
   comando ou no Git. Fazer backup e ensaiar a restauração antes da produção.
   A 007 cria `pedidos_preco`; a 008 cria `retencao_arquivos`. Não reescrevem as
   migrações anteriores nem alteram os preços existentes.
3. Depois de conferir as migrações e os testes de concorrência nesse banco,
   definir `IDEMPOTENCIA_PRECOS_ATIVA=true` no backend e reiniciá-lo. Confirmar
   `/health/ready` e a capacidade `idempotencia_disponivel` em `/precos/permissoes`.
   A saúde exige a 007 quando a função está ativa. Migrações opcionais já
   presentes continuam sujeitas à conferência de hash/estado; versões
   desconhecidas, divergentes ou em execução não são ignoradas.
4. Confirmar Render e Vercel no SHA publicado, API HTTPS e CORS com a origem web
   exata. O cabeçalho `Idempotency-Key` é permitido no preflight. Conferir login,
   preço, consulta do recibo após perda de confirmação e navegação das listas.
5. Configurar e executar primeiro a prévia de retenção abaixo. Não há novo cron
   nem exclusão automática ao implantar o código.

As migrações e a ativação do flag descritas acima já foram aplicadas e conferidas
no projeto. O roteiro permanece como referência para novos ambientes; a garantia
durável exige a 007 e o flag ativo.

## Envios de preços

`POST /precos/lote` e as rotas individuais aceitam `Idempotency-Key` com 32
caracteres hexadecimais minúsculos. Conta e chave formam a identidade. O hash
normaliza posto, produtos, preços e referências de foto. GPS não compõe o hash.
A conta é bloqueada antes da leitura do recibo; recibo, preços, Karma e eventos
são confirmados na mesma transação. Repetir conteúdo idêntico devolve os IDs
originais, sem novos efeitos. Conteúdo diferente com a mesma chave retorna 409.

`GET /precos/pedidos/<chave>` exige a mesma conta autenticada e não pede GPS nem
grava preços. Um 404 não prova que uma requisição concorrente terminou: uma
tentativa posterior usa a **mesma chave**. Não existe reenvio automático.

O aplicativo guarda chave e rascunho por API, conta e posto antes do envio.
Não guarda JWT, senha ou GPS do usuário nessa pendência. Reabrir o formulário
permite consultar a confirmação. Sucesso e recusa definitiva sem gravação
limpam o rascunho; conflito ou falha incerta o preservam. A exclusão confirmada
da conta limpa as pendências locais dessa conta/API. Logout preserva a pendência
para recuperação. Recibos mínimos no banco ficam até a exclusão da conta
(FK CASCADE); apagá-los por prazo permitiria duplicações tardias.

## Listas completas

`GET /notificacoes` e `GET /atividade/karma` aceitam `antes=<id>` e `limite`
(padrão 50, máximo 100). Ordenam por ID decrescente e devolvem
`proximo_cursor` ou `null`. Usar esse cursor na chamada seguinte até `null`.
Saldo e contagem de não lidas se referem à conta inteira. IDs/limites inválidos,
negativos, repetidos ou além de BIGINT são recusados. Novas inserções não
deslocam os itens antigos como ocorreria com offset.

As telas carregam páginas anteriores sob demanda; atualização, saída da tela ou
troca de sessão cancela/descarta respostas antigas. Falha da página adicional
preserva os dados já exibidos. API antiga sem cursor continua compatível.

## Política de retenção implementada

São padrões operacionais configuráveis do projeto, não uma declaração de prazo
legal. O responsável deve revisar os prazos antes de ativar a limpeza externa.
`GET /politica-retencao` informa a configuração da API e Configurações a exibe.
Manter iguais os prazos do backend e do executor.

| Dado | Padrão e proteção | Variável |
| --- | --- | --- |
| Foto privada de serviço | 30 dias **após revisão**; pendentes e datas desconhecidas preservadas | `RETENCAO_IMAGENS_DIAS` |
| Foto de totem | 30 dias após `server_modified` do Dropbox; preço e Karma preservados, referência de foto removida | `RETENCAO_IMAGENS_DIAS` |
| Foto privada sem solicitação | Carência de 7 dias | `RETENCAO_ORFAOS_DIAS` |
| Backups locais reconhecidos | 30 dias, mantendo pelo menos 2 recentes por família/tipo | `RETENCAO_BACKUPS_DIAS`, `RETENCAO_BACKUPS_MINIMOS` |
| Registro de limpeza concluída | 90 dias; registro de limpeza pendente é preservado para retomada | `RETENCAO_RECIBOS_LIMPEZA_DIAS` |
| Recibo de preço e rascunho local | Até exclusão da conta / confirmação do envio, conforme descrito acima | Sem TTL de recibo de preço |
| Artefatos desta operação no Actions | 14 dias; demais workflows mantêm os prazos que já possuíam | `retention-days` do workflow |

Fotos privadas expiradas retornam 410 ao administrador mesmo antes da limpeza
física. A limpeza não apaga preços, votos ou contas. Preserva solicitações e seus
hashes de comprovação. Não limpa o histórico Git, cópias fora da pasta autorizada,
lixeira/versões do provedor nem backups mantidos por TiDB/Render: esses prazos e
a restauração precisam de verificação externa separada.

## Executar retenção

O workflow **Retencao - previa e limpeza manual** só executa por
`workflow_dispatch` na main. `aplicar=false` é o padrão. Antes de usar, conferir:

- Secret `RETENCAO_DATABASE_URL` e `RETENCAO_DB_CA_PEM` quando a CA específica
  for necessária. Usar um dos modos Dropbox abaixo.
- Para autenticação renovável, preferir `RETENCAO_DROPBOX_REFRESH_TOKEN` e
  `RETENCAO_DROPBOX_APP_KEY`. `RETENCAO_DROPBOX_APP_SECRET` é opcional no fluxo
  PKCE e necessário quando o aplicativo usa o fluxo confidencial correspondente.
  No Render, os nomes equivalentes são `DROPBOX_REFRESH_TOKEN`,
  `DROPBOX_APP_KEY` e, quando necessário, `DROPBOX_APP_SECRET`.
- Como alternativa legada, `RETENCAO_DROPBOX_TOKEN`. O token expirado anterior
  não foi copiado para os secrets; o projeto usa a renovação via PKCE.
- Variable `RETENCAO_BANCO_ESPERADO`, com o nome exato do banco revisado.
- Variáveis de dias, se diferentes dos padrões; mesmas definições na API.
- Migração 008 aplicada e permissões mínimas do usuário do banco e do token
  Dropbox: listar/consultar arquivos, consultar links existentes e remover
  arquivos somente nas pastas de evidências. A prévia exige leitura, não cria links.

Rodar a prévia, revisar quantidades e identificadores no artefato e só então
rodar com `aplicar=true`. Cada execução considera no máximo 25 imagens. O resumo
não inclui imagens, tokens, URLs privadas ou mensagens do driver. Se houver
falha, não presumir limpeza concluída: revisar o resumo e repetir a operação
limitada. O registro persistido permite retomar arquivo já removido sem excluir
de novo nem perder a atualização da referência no banco.

CLI local (variáveis de conexão e token já fornecidas ao processo, TLS validado):

```powershell
python -B scripts/executar_retencao.py --imagens --banco NOME_EXATO --saida relatorios/retencao-previa-nova.json
python -B scripts/executar_retencao.py --imagens --banco NOME_EXATO --aplicar --saida relatorios/retencao-aplicacao-nova.json
python -B scripts/executar_retencao.py --backups-dir backups --saida relatorios/backups-previa-nova.json
```

Para backups locais, somente arquivos de padrões reconhecidos dentro de
`back_end/backups`, sem remoção recursiva. Confere caminho absoluto, data e hash,
recalcula a proteção das cópias recentes antes de cada remoção. Mudança de arquivo
interrompe a aplicação. Fotos conferem a revisão exata do Dropbox na exclusão
(`parent_rev`), conforme a [API oficial](https://docs.dropboxapi.com/dropbox-api/api-reference/user-endpoints/files/delete-v-2).
Pastas, nomes inesperados, versões alteradas e listagens incompletas não são
removidos. Não foi executada limpeza externa ou de backups reais aqui.

## Limites da validação

Os testes offline cobrem perda de confirmação de commit, rollback, conteúdo
divergente, recuperação de rascunho, páginas com inserção concorrente, retomada de
limpeza, mudança de versão, fotos pendentes, hashes e confinamento de backups.
Simulação/SQLite não comprovam DDL, concorrência e deadlocks em InnoDB/TiDB.
O ensaio complementar restaurou o backup em MySQL 8.4 local com TLS e conferiu
duas requisições concorrentes, conforme o relatório operacional. O Dropbox foi
validado com imagens exclusivamente sintéticas e credenciais renováveis reais.
Os testes de aparelho e uso humano continuam no checklist de homologação,
preservado no repositório.
