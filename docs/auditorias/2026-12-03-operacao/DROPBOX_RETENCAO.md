# Fotos e retenção — 03/12/2026

A autorização Dropbox foi concluída e as credenciais renováveis foram
configuradas no ambiente local, no Render e no GitHub Actions. O teste real
conferiu upload/leitura privada e uma imagem pública de totem retornando JPEG
com HTTP 200. A prévia e a aplicação manual de retenção terminaram sem erros,
com zero candidatos. Nenhum arquivo de usuário foi excluído.

## Aplicativo e configuração

- Aplicativo `LitroDeOuroFotos`, com acesso somente à própria pasta.
- A conta autenticada não tinha aplicativo anterior ou pastas do projeto. Antes
  da configuração, o TiDB tinha 17 preços sem foto e zero solicitações de serviço
  ou recibos de retenção. Não foi realizada migração de imagens entre contas.
- Criação, termos e novo acesso foram autorizados especificamente. Os aceites
  que a revisão automática bloqueou foram concluídos pelo usuário na página.
- Escopos concedidos: `files.metadata.read`, `files.content.read`,
  `files.content.write`, `sharing.read` e `sharing.write`. Sem acesso ao Dropbox
  inteiro, contatos ou alterações da conta.
- OAuth com PKCE e acesso offline: `DROPBOX_APP_KEY` e `DROPBOX_REFRESH_TOKEN`.
  Não foi revelado o segredo do aplicativo, nem necessário `DROPBOX_APP_SECRET`.
- Os dois campos foram adicionados ao `.env` local e ao Render. As demais
  variáveis foram preservadas. A primeira transferência pela interface recebeu
  o marcador de ocultação e falhou no runtime. Após usar a visualização explícita
  da configuração local, os dois valores foram comparados por igualdade, sem
  exibi-los, e corrigidos no Render. A configuração válida foi aplicada no deploy
  `dep-dc8p46utlv9c73djoujg`, em `43012f251d46918336ba18c51287086d516f3064`.
- GitHub Actions: `RETENCAO_DROPBOX_APP_KEY` e `RETENCAO_DROPBOX_REFRESH_TOKEN`
  cifrados, junto de `RETENCAO_DATABASE_URL` e `RETENCAO_BANCO_ESPERADO` já
  autorizados. O token legado expirado não foi copiado para os secrets.
- Credenciais e cópia anterior do `.env` permanecem em arquivos ignorados dentro
  de `back_end/backups/dropbox-operacao-20261203`. O servidor temporário de OAuth,
  restrito a loopback e protegido por sessão/origem/CSRF, foi encerrado.

O uso da API é gratuito, inclusive com conta gratuita, conforme o
[suporte oficial Dropbox](https://www.dropbox.com/en_GB/developers/support).
O [Dropbox Basic oferece 2 GB](https://help.dropbox.com/plans/dropbox-basic-faq).
Não foi contratada assinatura ou avaliação de plano pago. O espaço e os limites
do provedor continuam se aplicando.

## Correção comprovada dos links públicos

O Dropbox retornou um link moderno com `rlkey` antes de `dl`. A substituição
textual antiga de `?dl=0` não alcançava esse formato: o teste recebia HTML de
prévia com HTTP 200. A nova função compartilhada interpreta os parâmetros,
preserva a chave do link, remove modos anteriores `dl`/`raw` e define `raw=1`,
conforme a [documentação oficial](https://help.dropbox.com/share/force-download).

Fotos de totem usam essa função. A retenção reconhece a mesma URL direta e a URL
original, mantendo a compatibilidade com links antigos. Três testes de regressão
cobrem link moderno, modos repetidos e desvinculação das referências corretas,
preservando os preços e outras fotos.

## Ensaio real das fotos

Somente imagens sintéticas com identificador aleatório foram usadas. Nenhum
preço, Karma ou solicitação foi criado no TiDB por esse ensaio.

| Verificação | Resultado |
| --- | --- |
| Nova autenticação com refresh token | API Dropbox acessível em clientes independentes |
| Foto privada de serviço | Upload e leitura dos mesmos bytes; zero links públicos |
| Foto de totem | Upload e link público; redirecionamento 302 seguido de 200 `image/jpeg`, mesmos bytes |
| Limpeza dos arquivos de teste | Dois removidos no ensaio final, com conteúdo e revisão conferidos |
| Ensaios anteriores de diagnóstico | Seus dois arquivos sintéticos também foram removidos em cada rodada |

O resultado final está em [fotos-dropbox.json](fotos-dropbox.json), sem URLs de
acesso, códigos OAuth ou tokens. A validação é do armazenamento e compartilhamento
reais usados pelos serviços; não substitui testes de câmera ou aparelho.

A conferência final também chamou `POST /ia/ler-totem` na API Render publicada,
com imagem sintética e a opção de guardar comprovante. O fluxo real
Render → Gemini → Dropbox retornou 200, leu os quatro preços de teste e devolveu
a foto pública com `raw=1`, HTTP 200 e tipo `image/jpeg`. O arquivo sintético
retornado foi removido com conferência da revisão. As contagens de preços e
solicitações e a soma de Karma permaneceram iguais antes/depois; nenhuma rota
de cadastro de preços foi chamada. Evidência sem JWT, URLs ou credenciais em
[foto-api-render.json](foto-api-render.json).

## Retenção autenticada

Prazos preservados: imagens por 30 dias, órfãs por 7 dias, backups por 30 dias
mantendo pelo menos duas cópias recentes por família, recibos de limpeza por
90 dias. Fotos de serviço pendentes ou sem revisão/data conhecida são protegidas.
Recibos de preços permanecem até exclusão da conta para impedir duplicações.

| Execução | Modo | Resultado |
| --- | --- | --- |
| CLI local, TiDB com TLS | Prévia, limite 25 | Zero candidatos, zero erros |
| [Actions 47141855148](https://github.com/odethemets/litro_de_ouro_app/actions/runs/47141855148) | `aplicar=false` | Aprovada; zero candidatos/removidos |
| [Actions 47142222190](https://github.com/odethemets/litro_de_ouro_app/actions/runs/47142222190) | `aplicar=true`, após revisão da prévia | Aprovada; zero candidatos/removidos e zero recibos expirados |
| [Actions 47143090524](https://github.com/odethemets/litro_de_ouro_app/actions/runs/47143090524) | Prévia do commit com links corrigidos | Aprovada; zero candidatos/removidos e zero erros |

As duas primeiras execuções Actions usaram o SHA
`d8571d98e827c1862fcdb7d8d19da97e662cede2`, antes da correção dos links modernos.
O workflow e sua autenticação não foram alterados pela correção; a lógica de
URLs recebeu os testes de regressão adicionais. A terceira prévia e o teste real
da API usaram `43012f251d46918336ba18c51287086d516f3064`, cuja CI aprovou 826
casos backend, dois scripts de assertivas, 316 casos frontend, tipos, lint e
exportação. Resumos estão em
[retencao-actions.json](retencao-actions.json).

O workflow continua **manual**, com prévia por padrão e máximo de 25 imagens.
Nenhum cron foi criado ou alterado. Não havia arquivos expirados nesta conta;
portanto, não se apresenta exclusão real de imagem antiga como teste executado.
As exclusões reais feitas aqui foram somente dos arquivos sintéticos do ensaio.

## Verificações e limites

- Runner completo: 61 arquivos, 826 casos unittest e dois scripts de assertivas
  aprovados; Pyright em 175 arquivos, zero erros e avisos.
- A CI e a publicação do commit final são conferidas separadamente na entrega.
- Testes de uso humano e aparelho continuam no checklist existente.
- As 92 linhas de eletropostos pendentes por informação/identidade e a validação
  de novas fontes externas OSM não são encerradas por esta configuração Dropbox.
