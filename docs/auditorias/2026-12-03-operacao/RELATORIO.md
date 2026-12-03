# Operação e importação de eletropostos — 03/12/2026

Continuação posterior: [eletropostos e fontes OSM](../2026-12-03-fontes/RELATORIO.md)
registra mais sete cadastros completos, 83 pendências atuais e as capturas OSM
validadas. Os números abaixo descrevem a operação anterior, sem somar essa carga.

O TiDB recebeu as migrações 007/008 e 13 eletropostos completos. A API pública
exibe os 13 novos registros. Uma nova prévia da mesma carga propõe zero
inserções e reconhece os 13 como existentes. A autorização Dropbox foi concluída
com PKCE no plano gratuito, e fotos/retenção foram validadas conforme o
[relatório específico](DROPBOX_RETENCAO.md). Nenhum arquivo de usuário foi excluído.

## Banco e idempotência

- Backup integral consistente: 16 tabelas, 381 registros. SHA-256:
  `e8b16048a29e6712d9e0a818f8a2e03c18c0b2d223aa81241973a836d934b8b7`.
- Restauração em MySQL 8.4 descartável conferida por contagem e hash de cada
  tabela. Certificado local com CA e hostname/IP validados; TLS preservado.
- Migrações 007/008 ensaiadas nesse MySQL e depois aplicadas/conferidas no TiDB
  `litro_de_ouro`, sem reescrever as migrações anteriores.
- Duas requisições simultâneas com a mesma chave: um preço, um recibo e 5 pontos,
  com os mesmos IDs nas duas respostas. Consulta de recibo retornou 200.
- Container descartado. Backup com dados pessoais permanece somente em
  `back_end/backups/ensaio-20261202`, ignorado pelo Git. Não foi publicado.
- `IDEMPOTENCIA_PRECOS_ATIVA=true` salva no Render com autorização específica.
  Conferência na API publicada: `/precos/permissoes` retornou 200,
  `idempotencia_disponivel=true`, administrador sem GPS e sem Karma.
- `/health/live` e `/health/ready` retornaram 200. O primeiro acesso à instância
  gratuita expirou; os timeouts não foram aumentados como correção.

O Render foi inicialmente observado no SHA `0d5eef1863d8b971fae2d6967749e6d72207103e`
e depois publicado em `d8571d98e827c1862fcdb7d8d19da97e662cede2`, com CI e Vercel
aprovadas. As variáveis Dropbox foram aplicadas nesse último SHA.
O deploy automático estava desativado após rollback e essa preferência foi
preservada. As alterações desta etapa recebem outro commit e devem ser
conferidas no deploy manual correspondente.

## Planilha e carga

Arquivo original preservado: `eletropostos_joao_pessoa_105_completo(1).xlsx`.
SHA-256 `b7828eed8864b99f477de878e87e9575cea5b9470ffcf938185d7401f3a61617`.

A planilha tinha 105 nomes/URLs e não continha endereços ou coordenadas nas
linhas. As 105 páginas foram consultadas por HTTPS, com concorrência limitada,
data e hash, respeitando robots.txt. Não foram executadas fórmulas ou instruções
da planilha nem scripts das páginas. Só os dados públicos da estação foram
extraídos. Dados pessoais do dono e comentários não integram a carga.

Critério confirmado pelo usuário: nome, endereço/bairro, cidade/UF, coordenadas,
horário, tarifa e dados de carregador publicados. Não foram preenchidas lacunas
por suposição. Potências publicadas/relatadas no diretório permanecem com essa
origem; não equivalem a medição física feita pelo aplicativo.

| Resultado das 105 linhas | Quantidade |
| --- | ---: |
| Cadastradas | 13 |
| Incompletas, indisponíveis ou com fonte divergente | 91 |
| Identidade física ambígua, não cadastrada | 1 |

Dois endereços BYD divergem entre o diretório e o
[site oficial da Parvi BYD](https://www.parvibyd.com.br/quem-somos) e foram
excluídos da carga. A PG Prime ficou pendente: há cadastro existente com nome
compatível, número próximo na mesma avenida e coordenada divergente. Não foi
criada outra estação nem alterado o cadastro existente para resolver a dúvida.

A deduplicação compara chave, nome, logradouro/número e distância contra todo o
catálogo, incluindo postos convencionais e candidatos do próprio lote. Casos
ambíguos não entram silenciosamente. A aplicação bloqueou a conta administrativa
e o catálogo, refez a comparação e exigiu o hash da prévia. Mudança de fonte ou
estado aborta a gravação. Backup anterior e relatório separados foram salvos.

Os 13 novos têm uma única oferta manual de recarga cada. Total atual: **80
postos, dos quais 25 eletropostos**. Nenhum preço observado, Karma ou evento foi
criado por essa carga. Tarifas externas, conectores e demais informações estão
preservados como proveniência; não foram apresentados como contribuições ou
preços medidos no momento da importação.

Conferência posterior: 13/13 visíveis no catálogo público, sem ausência de IDs.
Nova prévia: 0 inserções, 13 existentes, 91 incompletos e 1 ambíguo. Evidências
selecionadas acompanham este relatório; capturas brutas permanecem nos relatórios
locais. O arquivo local `eletropostos_joao_pessoa_vatts_lote_pronto.json`, que já
existia, foi preservado e não foi incluído automaticamente nesta carga.

## Retenção e Dropbox

O usuário autorizou explicitamente guardar a conexão TiDB no GitHub Actions do
repositório público `odethemets/litro_de_ouro_app`. Configurados e conferidos:
secret cifrado `RETENCAO_DATABASE_URL` e variável `RETENCAO_BANCO_ESPERADO`.
Senhas, URLs com credenciais e tokens não constam do relatório ou do código.

A primeira prévia de retenção encontrou `AuthError`; a conferência confirmou
`expired_access_token`. O código agora permite
OAuth com renovação automática, usado tanto em fotos privadas/totens quanto no
executor de retenção. O token legado continua compatível. Configuração parcial
de renovação é recusada, sem cair silenciosamente no token expirado.

Após o login, a conta não tinha aplicativo ou pastas de fotos do projeto. O TiDB
também não tinha referências de fotos: 17 preços sem foto e zero solicitações.
Com autorização específica, o usuário criou `LitroDeOuroFotos`, restrito à própria
pasta, aceitou os termos e confirmou as cinco permissões e o acesso OAuth.
As credenciais renováveis foram configuradas no ambiente local, no Render e nos
secrets do GitHub Actions. A prévia autenticada local e no Actions retornou zero
candidatos e zero erros. Não foi criado novo cron. Detalhes e evidências ficam
no [relatório Dropbox/retenção](DROPBOX_RETENCAO.md).

Preparação operacional: instalar `back_end/requirements-operacao.txt` no ambiente
administrativo para configurar secrets cifrados pela API oficial. A chave e o
refresh token do Dropbox devem ficar em arquivo ignorado dentro de `backups/`,
nas variáveis do Render e nos secrets equivalentes do workflow, nunca no Git.
O SDK usa o refresh token conforme o
[exemplo oficial de OAuth PKCE](https://github.com/dropbox/dropbox-sdk-python/blob/main/example/oauth/commandline-oauth-pkce.py).

## Verificação

- Runner completo: **61 arquivos aprovados, 826 casos unittest em 59 suítes e
  dois scripts de assertivas**, sem acesso a banco real nesses testes offline.
- Dois desses casos verificam escape da conexão e ausência de credenciais no
  relatório de configuração. A CI do commit enviado é acompanhada separadamente.
- Pyright: 175 arquivos, zero erros e zero avisos.
- A CI instala também a dependência opcional de XLSX da ANP, evitando omitir
  os testes desse formato. O gerador local de certificados importa os OIDs
  explicitamente, compatível com a versão instalada no runner Linux.
- Cobertura nova: campos ausentes, fórmulas/URLs indevidas, extração sem execução
  de scripts, identidade física, proximidade ambígua, endereços divergentes e
  autenticação Dropbox renovável/legada sem expor valores nos erros. Três casos
  adicionais conferem os links modernos e o reconhecimento deles pela retenção.
- Ensaios reais locais e leituras de produção descritos acima são evidências
  adicionais e não são somados aos 826 casos.
- Testes de aparelho, permissões e uso humano permanecem fora do escopo pedido.

Os resultados de CI e o SHA final enviado são informados na entrega. Este
registro distingue as imagens sintéticas removidas dos arquivos reais de usuário.
