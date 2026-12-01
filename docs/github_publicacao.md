# GitHub Actions e publicação — 01/12/2026

## Base e evidências

Base revisada: `ca2c2fa8bd6f67484dabf70d3e24c91fa7ad1205`.
Os 789 arquivos do ZIP recebido coincidiram com os blobs da árvore desse commit.
O status Vercel desse commit foi `success`; isso comprova o status reportado pela
integração, não os fluxos visuais ou o acesso ao banco pelo backend publicado.

Um diagnóstico manual de `alertas.yml` foi solicitado com `processar=false`:
https://github.com/odethemets/litro_de_ouro_app/actions/runs/46740088959

O GitHub registrou conclusão `success` no commit base. Nenhuma rodada de
processamento foi solicitada. O conteúdo JSON do log não pôde ser obtido pela
rede deste ambiente; não há uma contagem nova de eventos publicada aqui.
Uma execução agendada anterior constava como `skipped`. Confira a variável de
habilitação na interface; seus valores não puderam ser consultados pela API.

A API do GitHub recusou a leitura da lista de secrets e variáveis com HTTP 403.
Isso é uma limitação de escopo da integração, não prova de que esses campos
estejam ausentes. Não foi criado, alterado ou apagado nenhum deles.

A rede deste ambiente bloqueou as requisições HTTP aos domínios públicos Render
e Vercel. Não é uma resposta de erro comprovada da aplicação; as verificações
HTTP abaixo permanecem para execução fora deste ambiente.

## Alterações preparadas

- `alertas.yml`: actions oficiais com Node.js 24, testes antes do acesso ao banco
  e secrets restritos à etapa do executor. Python permanece 3.12.
- `osm_fonte.yml`: chama o CLI compartilhado `capturar_fonte_osm.py`; mantém
  outputs, hash, artefato e concorrência. Não recebe secrets de banco.
- `osm_sync.yml` e `osm_operacao.yml`: actions atualizadas, preservando flags,
  agendamentos, backup e lógica de aplicação.
- `test_captura_overpass.py`: migra testes que extraíam funções do YAML para os
  serviços e CLI reais. Mantém testes temporais e de recuperação, com a política
  atual de recusar JSON/fonte inválida sem repetir; inclui o contrato GITHUB_OUTPUT.
- `AUTOMACAO_OSM.md`: substitui a seção antiga de configuração Aiven pelos nomes
  efetivamente usados pelos workflows atuais no TiDB.

As quatro actions foram fixadas em commits oficiais verificados via GitHub:
checkout v6, setup-python v6, upload-artifact v6 e download-artifact v7.
Workflows manuais de diagnóstico HTTP antigos foram preservados.

Validação local: 164 testes em 12 suítes, todos aprovados; actionlint 1.7.12
aprovou os quatro workflows; Pyright do teste migrado sem erros ou avisos.
Transporte externo e banco foram simulados nessas suítes. Não houve aplicação
OSM, migração, seed ou processamento de fila nesta validação.


A captura municipal atualizada também foi executada no GitHub, na branch da
PR, no commit 8e38f536210f99ae39338990122ffd3fda406572. Testes, captura/validação
e upload do artefato concluíram com sucesso, sem secrets ou acesso ao banco:
https://github.com/odethemets/litro_de_ouro_app/actions/runs/46741319996

Essa execução valida a captura e seu upload; não comprova comparação com o TiDB,
aplicação OSM ou agendamento automático.

## 1. Publicar os arquivos da revisão

Revise a PR ou aplique os arquivos completos sobre a mesma base e publique na
main. Preserve alterações posteriores, se a main já tiver avançado. Não aplique
um patch invertido nem substitua arquivos indiscriminadamente de outra revisão.
A publicação da main pode acionar as integrações automáticas já configuradas.

## 2. Alertas — configuração na interface

Settings → Secrets and variables → Actions.

Secrets:

| Nome | Conferência |
| --- | --- |
| `ALERTAS_DATABASE_URL` | Preserve a conexão válida já utilizada no diagnóstico; não copie seu valor para o chat. |
| `ALERTAS_DB_CA_PEM` | Opcional quando a cadeia TLS já é confiável no runner. Preserve a CA existente quando necessária. |

Variables:

| Nome | Valor |
| --- | --- |
| `ALERTAS_BANCO_ESPERADO` | `litro_de_ouro` |
| `ALERTAS_AGENDADOS` | `true` para habilitar o processamento agendado; `false` para mantê-lo desativado. |

Depois do merge, execute Actions → Alertas - processar fila → Run workflow na
main, com processar desmarcado. Confira status e modo diagnóstico. Para uma
rodada limitada, marque processar explicitamente. O cron processa até 100 eventos
por rodada nos minutos 7/17/27/37/47/57, sujeito a atrasos e limites do GitHub.
Não é um serviço contínuo com garantia de latência de dez minutos.

Para confirmar ativação do cron, confira uma execução com evento `schedule`
concluída, não apenas uma execução manual verde. Se for `skipped`, verifique a
branch e a variável de habilitação. Alertas são avisos na central do app; o job
não implementa push do navegador ou e-mail por si só.

## 3. OSM — começar sem acesso ao banco

Execute Actions → Fonte OSM - Joao Pessoa - sem banco → Run workflow na main.
Revise os arquivos fonte.json, manifesto.json e relatorio.json do artefato.
A execução deve conferir a fonte municipal e publicar sha256_fonte.

Não habilite escrita para testar captura. Mantenha `OSM_OPERACAO_AGENDADA` e
`OSM_ESCRITA_AGENDADA` em `false` nesta validação. A prévia agendada e comparação
podem permanecer desligadas com `OSM_PREVIA_AGENDADA=false` e
`OSM_PREVIA_COM_BANCO=false`.

Para comparação posterior somente de leitura, configure `OSM_BANCO_ESPERADO`
como `litro_de_ouro` e os secrets de leitura: OSM_DB_HOST, OSM_DB_PORT,
OSM_DB_USER, OSM_DB_PASSWORD, OSM_DB_NAME e a CA opcional OSM_DB_CA_PEM.
Use um usuário com permissões de leitura adequadas. Não foram criados usuários
ou concessões de banco nesta revisão.

Os secrets OSM_WRITE_DB_* são destinados à aplicação, que continua dependente
da decisão de escrita, de backup e dos limites existentes. Não são necessários
para a captura sem banco.

## 4. Render — conferir a publicação do backend

Serviço: https://litro-de-ouro-app.onrender.com

Confira no painel o commit implantado. Deve conter ca2c2fa ou revisão posterior
que preserve suas mudanças. Um status Vercel não comprova deploy do Render.

Configuração coerente com o repositório:

- Branch de produção: main.
- Root Directory: back_end.
- Build Command: python -m pip install -r requirements.txt.
- Start Command: gunicorn run:app --bind 0.0.0.0:$PORT --timeout 120.
- APP_ENV: production.
- CORS_ORIGINS: https://litrodeouroapp-frontend.vercel.app.
- ADMIN_USUARIO_IDS: preservar a lista autorizada; a conta conhecida é 30001.
- SECRET_KEY: preservar o segredo privado válido já utilizado.
- Conexão TiDB e CA: preservar a configuração privada válida do serviço.

Não coloque migrações, seeds ou importadores no Build/Start Command.
Não desative TLS nem sobrescreva todos os campos de ambiente com exemplos.
Confira que não ficaram workers antigos dedicados gravando horários locais;
a política UTC e os limites legados estão em datas_utc.md.

Use /health/ready como verificação de prontidão após confirmar HTTP 200. Um 503
exige diagnóstico de configuração ou migrações; não é motivo para aplicar DDL
automaticamente. /health/live comprova apenas saúde do processo.

## 5. Vercel — conferir o frontend

Produção: https://litrodeouroapp-frontend.vercel.app

- Branch de produção: main.
- Root Directory: front_end.
- EXPO_PUBLIC_API_URL no ambiente Production:
  https://litro-de-ouro-app.onrender.com
- Preserve os comandos definidos em front_end/vercel.json: npm ci, validação
  da URL e npm run vercel-build, saída dist.

A URL pública do backend é incorporada ao build web. Alterá-la exige novo build.
Não coloque credenciais de banco, SECRET_KEY ou chaves privadas em EXPO_PUBLIC_*.

## 6. Conferência HTTP somente de leitura no PowerShell

```powershell
& {
    $apiLdo = "https://litro-de-ouro-app.onrender.com"
    $origemLdo = "https://litrodeouroapp-frontend.vercel.app"

    Invoke-RestMethod -Uri ($apiLdo + "/health/live") -TimeoutSec 90
    Invoke-RestMethod -Uri ($apiLdo + "/health/ready") -TimeoutSec 90

    $postosLdo = @(Invoke-RestMethod -Uri (
        $apiLdo + "/postos?combustiveis=recarga_eletrica&referencia=recarga_eletrica&incluir_estimativas=0"
    ) -TimeoutSec 90)
    Write-Host "Estações retornadas: $($postosLdo.Count)"
    $postosLdo | Select-Object id, nome, unidade_referencia, preco_referencia

    $corsLdo = Invoke-WebRequest -UseBasicParsing -Method Options -Uri (
        $apiLdo + "/notificacoes/1/lida"
    ) -Headers @{
        Origin = $origemLdo
        "Access-Control-Request-Method" = "PUT"
        "Access-Control-Request-Headers" = "authorization,content-type"
    } -TimeoutSec 90
    $corsLdo.Headers["Access-Control-Allow-Origin"]
    $corsLdo.Headers["Access-Control-Allow-Methods"]
    $corsLdo.Headers["Access-Control-Allow-Headers"]
}
```

O OPTIONS não marca a notificação como lida e não precisa de token. A origem
permitida deve ser a origem exata da Vercel, métodos devem incluir PUT e os
cabeçalhos devem permitir Authorization/Content-Type. Isso não substitui testar
o PUT autenticado na interface com uma notificação da própria conta.

No navegador, confira lote com dois produtos no celular, senha incorreta na
alteração de e-mail com mensagem visível, leitura de notificações, zoom e voz.
Preços observados e referências médias devem permanecer distintos; estação sem
tarifa observada não significa gratuita. Não foi executado teste físico nesta
revisão. Idempotência persistente e concorrência real continuam com os limites
registrados em disponibilidade_precos.md.
