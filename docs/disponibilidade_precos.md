# Disponibilidade antes do cadastro de preços — Bloco 4

## Regra vigente

As três URLs passam pelo mesmo serviço transacional:

- `POST /precos`;
- `POST /postos/<id>/precos`;
- `POST /precos/lote`.

`app/rotas/precos.py::registrar_preco_validado` converte o envio individual
em um lote de um item e chama `services/precos_lote.py`.
Não foi necessário duplicar ou substituir a regra de disponibilidade.

A oferta efetiva é `COALESCE(disponivel_manual, disponivel_osm)`: zero manual
prevalece sobre OSM positivo, e um manual prevalece sobre OSM negativo.
Somente `NULL` significa ausência de decisão manual. Dados de disponibilidade
e privilégios declarados pelo cliente não substituem a consulta ao banco.

Para produto compatível com o tipo do posto, oferta efetivamente negativa
recusa um novo cadastro com HTTP 409,
`codigo=PRODUTO_INDISPONIVEL` e mensagem com o produto. Todos os itens são
conferidos antes do primeiro INSERT; um item recusado bloqueia o lote inteiro,
sem preço, Karma, histórico de Karma ou evento parcial.
Incompatibilidade por tipo continua usando o HTTP 400 já existente.

Oferta desconhecida continua desconhecida: para líquidos/GNV em posto
convencional, não impede o preço e não é confirmada como efeito colateral.
As restrições existentes por tipo foram preservadas: posto convencional exige
recarga confirmada para cadastrar tarifa elétrica; eletroposto aceita somente
recarga, mantendo sua regra atual para oferta ainda desconhecida.

Administradores continuam sendo identificados no servidor, dispensados de GPS
e com zero Karma. Disponibilidade, tipo de posto, preço, autenticação e cooldown
continuam aplicáveis. A configuração administrativa não foi alterada.

## Divergências encontradas e mudança mínima

A falha histórica de não consultar disponibilidade no endpoint individual
já estava corrigida no código atual. A consulta existente usa `FOR UPDATE`
na oferta e ocorre dentro da transação, antes de qualquer escrita.

Foi reproduzido um problema de precedência: um lote confirmado, reenviado
depois de uma oferta se tornar negativa, recebia HTTP 409 antes de reconhecer
o registro recente. Agora o serviço verifica o cooldown de todos os itens
antes de reavaliar a disponibilidade. Retorna HTTP 429 `REGISTRO_RECENTE`,
preserva os registros anteriores e orienta conferir a atividade.

A leitura de cooldown também passou a usar `FOR UPDATE`, para reler o estado
confirmado após eventual espera por lock, em vez de depender de um snapshot
anterior. Um modelo de snapshot/current read reproduziu HTTP 201 indevido
antes dessa mudança e HTTP 429 sem nova contribuição depois dela. Isso é uma
regressão unitária do protocolo de consulta, não homologação de concorrência
num motor real.

## Transação, concorrência e limites

O fluxo existente inicia transação, trava a conta e o posto nessa ordem,
consulta contribuições recentes, trava as ofertas encontradas, confere todos
os produtos e só então grava preços/Karma/eventos. Mantém commit único e rollback
em recusas e falhas. A confirmação explícita de oferta e a revisão de serviços
também obtêm o lock do posto antes de escrever a oferta.

Essa coordenação depende dos escritores seguirem o mesmo protocolo e das
semânticas do banco. Uma consulta isolada não garante ausência de corrida.
No TiDB, locking reads pessimistas usam o estado confirmado atual; no modo
otimista conflitos são verificados na confirmação. A proteção de chaves
ausentes depende do isolamento e do plano; em READ COMMITTED, Point Get/Batch
Point Get não bloqueiam chaves inexistentes.
Ver [transações pessimistas do TiDB](https://docs.pingcap.com/tidbcloud/pessimistic-transaction/)
e [SELECT FOR UPDATE](https://docs.pingcap.com/tidb/stable/sql-statement-select/).

Não se presume que qualquer atualização externa obtenha o lock pai. Por exemplo,
o aplicador de metadados em `services/osm_online.py` atualiza a oferta com sua
coordenação própria; não se pode afirmar proteção uniforme de ausência de
relação contra todos os escritores. Não foram modificados jobs OSM, isolamento
global ou parâmetros do TiDB. Operações concorrentes reais, especialmente
inserção de oferta antes ausente, continuam exigindo ensaio em banco descartável.

## Cooldown não é recuperação idempotente

O código atual não tem chave de requisição nem resultado durável de lote.
Também não há contrato equivalente no payload frontend de preços. O mecanismo
existente é cooldown por conta/posto/produto, padrão de 15 minutos.

Um reenvio recente é recusado com HTTP 429 sem duplicar a contribuição. Isso
não devolve a resposta original, não identifica inequivocamente um mesmo lote
e não protege indefinidamente após o prazo. Não foi introduzido um cache em
memória nem inferida identidade por valores de preços, pois isso confundiria
envios distintos e não sobreviveria a workers/reinícios.

A recuperação exata do resultado original solicitada no texto do bloco não
existia nesta versão e permanece pendente de contrato de chave e persistência
transacional, com implementação e migração próprias. Este bloco proíbe migrações;
nenhuma foi criada ou aplicada para simular essa garantia.

Em commit sem confirmação, a resposta continua HTTP 500 com orientação de
conferir a atividade. Não se afirma que nada foi salvo. O frontend mantém o
resultado incerto e não faz repetição automática por falha de rede/5xx/408.

## Validação executada em 01/12/2026

| Suíte | Resultado |
| --- | --- |
| `test_disponibilidade_precos.py` | 14 aprovados |
| `test_precos_lote.py` | 15 aprovados |
| `test_precos_admin.py` | 21 aprovados |
| Frontend: `cadastro-preco-http.test.cjs`, `precos-lote.test.cjs`, `precos-admin.test.cjs` | 63 aprovados |
| Pyright nos serviços/rotas/testes relacionados | Zero erros e avisos |
| TypeScript frontend, `tsc --noEmit` | Aprovado |
| Frontend, `npm run lint` | Aprovado |

São 50 casos backend e 63 frontend distintos. As regressões foram executadas
em rotas Flask reais com autenticação sintética, SQL COALESCE em SQLite em
memória e efeitos de transação simulados. Os testes verificam respostas,
registros, pontos, eventos, rollback e commit incerto. A simulação de espera
por lock não comprova concorrência do TiDB/MySQL real.

Não houve conexão a banco de produção neste bloco, teste de escrita em TiDB,
commit Git, push, deploy ou migração. As alterações locais anteriores foram
preservadas.

## Arquivos alterados neste bloco

- `back_end/services/precos_lote.py`: cooldown anterior à reavaliação das ofertas,
  leitura com lock e orientação para conferir atividade.
- `back_end/tests/test_disponibilidade_precos.py`: nova matriz de rotas,
  triestado, permissões, transação e reenvio com estado alterado.
- `front_end/tests/cadastro-preco-http.test.cjs`: regressões HTTP 409 por retorno
  e exceção com mensagem identificando Gasolina Comum.
- `front_end/tests/precos-lote.test.cjs`: HTTP 409, produto identificado e uma
  única chamada, sem repetição automática.
- Este documento: regra, limites de idempotência/concorrência e evidências.

Os serviços e telas frontend já preservavam `error` em `FalhaCadastro.message`;
`AdicionarPreco/index.tsx` mostra essa mensagem em `Notice`. Não foi necessário
alterar código de tela ou APIs Expo/React Native.

## Conferência manual pendente

Em ambiente de teste com dados sintéticos, nunca alterando ofertas/preços reais
apenas para testar:

1. Abrir um posto disponível, preparar um preço e mudar a oferta para negativa
   em outra sessão de teste antes do envio. Confirmar a mensagem com o produto.
2. Num lote com gasolina e etanol, tornar somente etanol indisponível; conferir
   a recusa do lote inteiro e a ausência de novas contribuições/pontos/eventos.
3. Repetir com conta administrativa sem GPS: a indisponibilidade também bloqueia.
4. Com produto disponível, confirmar envio normal e política de Karma da conta.
5. Após confirmação, reenviar dentro do cooldown, inclusive depois de alterar
   a oferta: conferir mensagem de registro recente e atividade preservada.
6. Emular perda da resposta e conferir o estado incerto e a ação de consultar
   atividade, sem atribuir rollback a uma confirmação não recebida.

Não há teste visual executado no navegador/celular nem publicação destas mudanças.
