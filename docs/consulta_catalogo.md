# Consulta do catálogo — Bloco 3

Escopo: código local de leitura e testes. Nenhum commit Git, push, deploy,
migração ou alteração de dados no TiDB foi executado neste bloco.

## Problemas confirmados e correções

O catálogo limitava os candidatos a 500 por ID antes de aplicar disponibilidade,
bandeira, distância exata e ordenação final. A rota de preços atuais escolhia
`MAX(id)` e os históricos não desempatavam datas iguais por ID.

`services/selecao_catalogo.py` agora constrói a seleção no banco nesta ordem:

1. Coordenadas válidas e, quando há localização, uma faixa conservadora de
   latitude. Não há corte por longitude que perca pontos no antimeridiano.
2. Distância Haversine exata com raio terrestre de 6.371.008,8 metros, igual ao
   cálculo já usado pela aplicação. O SQL limita ao raio antes do TopN.
3. Bandeira normalizada, seleção de produtos e disponibilidade efetiva.
   Disponibilidade manual prevalece sobre OSM; desconhecido não vira positivo.
   Seleção múltipla mantém OR entre as ofertas confirmadas.
4. Ordenação da referência solicitada: preço ausente por último, observados
   antes de estimativas explícitas quando estas forem solicitadas, preço,
   distância exata e ID. Ordenação por distância usa distância exata e ID.
5. `LIMIT` final, atualmente 500 na rota. O Python recebe apenas esses postos
   e busca em lote suas ofertas e últimos registros, preservando a resposta.

Sem localização, não é inventado centro nem distância; por distância, o
desempate é o ID. Por preço, mantém-se a referência solicitada e ID como
desempate. Não foi adicionado parâmetro público ou alterado o formato da API.

## Último preço e históricos

O campo real do schema é `data_registro`. O critério compartilhado é:

```sql
ROW_NUMBER() OVER (
    PARTITION BY posto_id, produto
    ORDER BY data_registro DESC, id DESC
)
```

`services/consultas_precos.py` é usado pelo catálogo e por
`GET /postos/<id>/precos`. Um ID maior com data antiga não vence o registro
mais recente. O ID desempata datas iguais. Os dois nomes legados de recarga
(`Recarga Elétrica` e `Recarga Elétrica (kWh)`) são um único produto lógico.
O histórico aceita qualquer um dos dois nomes para consultar esse produto.

`GET /postos/<id>/historico` mantém limite de 5 e agora ordena por
`data_registro DESC, id DESC`. O histórico da conta em `GET /meus-registos`
mantém limite de 50 e o mesmo desempate. O cálculo de preço anterior nos
cadastros já usava data e ID e foi preservado.

Não há subconsulta correlacionada em `ON`. A seleção usa janelas/CTEs e joins
por igualdade. Não foram alteradas datas ou regras de fuso dos legados.
Referência técnica: [janelas do TiDB](https://docs.pingcap.com/tidb/stable/window-functions/)
e [funções numéricas](https://docs.pingcap.com/tidb/stable/numeric-functions-and-operators/).

As regras de elegibilidade próprias dos consumidores foram preservadas:
o catálogo descarta valor não positivo/inválido do último registro, sem
procurar um registro antigo para substituí-lo; não foi criado filtro de idade
ou de data futura. Os históricos preservam registros legados. A classificação
visual de frescor do frontend mantém sua política anterior.

## Produtos e médias

O catálogo continua fechado em gasolina comum, gasolina aditivada, etanol,
diesel, GNV e recarga elétrica. As unidades permanecem L, m³ e kWh.
Ordenação por preço compara apenas o produto de referência, sem empréstimo
de preço de outro combustível.

Sem o opt-in existente `incluir_estimativas=1`, ausência de preço observado
permanece nula. O opt-in anterior foi preservado para compatibilidade: médias
municipais continuam identificadas por `estimativa`, sem ID de registro,
autoria ou data de observação; não confirmam disponibilidade nem são usadas
como tarifas de eletropostos. Nenhuma média é gravada como preço observado.
A validação de proveniência existente continua obrigatória.

## Arquivos alterados

- `back_end/services/catalogo_postos.py`: usa a seleção SQL e o último preço
  compartilhado; mantém montagem em lote, campos públicos e regras triestado.
- `back_end/services/selecao_catalogo.py`: novo construtor parametrizado de
  filtros, Haversine, ordenação fechada e limite final.
- `back_end/services/consultas_precos.py`: novo critério compartilhado de
  classificação dos registros por posto/produto/data/ID.
- `back_end/app/rotas/postos.py`: preços atuais consistentes e histórico estável,
  incluindo os dois nomes legados da recarga.
- `back_end/app/rotas/atividade.py`: desempate estável no histórico da conta.
- `back_end/tests/test_catalogo_postos.py`: simulador reconhece SELECTs com CTE;
  os testes anteriores permanecem e são complementados por execução de SQL.
- `back_end/tests/test_consulta_catalogo_sql.py`: regressões observáveis usando
  SQLite sintético e as consultas reais, inclusive os cenários de 502 postos.
- `back_end/tests/integracao_consulta_catalogo.py`: executa a mesma suíte no
  TiDB usando CTEs que sombreiam todas as tabelas com valores sintéticos.

## Validação e limites

Resultados de 01/12/2026:

| Verificação executada | Resultado |
| --- | --- |
| `test_catalogo_postos.py` | 25 aprovados |
| `test_medias_iniciais.py` | 19 aprovados |
| `test_consulta_catalogo_sql.py`, SQLite sintético | 16 aprovados |
| `test_precos_lote.py` | 15 aprovados |
| `test_precos_admin.py` | 21 aprovados |
| `front_end/tests/catalogo.test.cjs` | 15 aprovados |
| Mesmos cenários SQL no TiDB 8.5.3 serverless | 16 aprovados |
| Pyright nos oito arquivos Python alterados/adicionados | Sem erros ou avisos |
| TypeScript frontend, `tsc --noEmit` | Aprovado |
| Frontend, `npm run lint` | Aprovado |

São 96 testes backend e 15 frontend distintos. Os 16 cenários da suíte SQL
também foram executados no TiDB; essa repetição não aumenta a contagem de
casos distintos. Evidência final:
`back_end/relatorios/catalogo-sql-tidb-20261201-bloco3-validado.json`.
Tentativas anteriores preservadas registram erros do adaptador das fixtures
(espaços/quebras de linha no SELECT e tipos DATE), corrigidos antes do resultado
final. Nenhuma dessas tentativas escreveu no TiDB.

Os testes de consulta cobrem corte após filtros, ordenação antes do limite,
raio exato, submetro, antimeridiano, bandeiras, consulta sem localização,
maior ID com data antiga, empate por ID, consistência de preços atuais e
históricos, recarga em kWh, nulos e médias com proveniência.

O runner de integração só permite uma instrução SELECT/WITH por consulta e
verifica banco e servidor. Não cria tabelas, nem mesmo temporárias, e não
executa DDL, INSERT ou UPDATE no TiDB. A escrita das fixtures acontece somente
no SQLite em memória. O TiDB recebe os valores em CTEs e executa as consultas.
Cada relatório registra os hashes dos fontes usados e preserva relatórios
de tentativas anteriores, sem credenciais.

Para repetir a integração de leitura, dentro de `back_end`, escolha uma saída nova:

```powershell
.\venv\Scripts\python.exe -B tests/integracao_consulta_catalogo.py --relatorio relatorios/catalogo-sql-tidb-NOVO.json
```

A seleção evita carregar o banco inteiro no Python, mas janelas e ordenação
podem percorrer muitos registros no servidor. Não houve benchmark nem criação
de índices. Continua existindo limite final de 500, sem paginação pública.
Não foi homologada concorrência entre gravações nem desempenho em escala.
O Docker local não estava disponível; não foi executado MySQL descartável.

Os serviços frontend `catalogoPostos.ts`, os parâmetros de filtros e o consumo
de `/postos/<id>/precos` no Feed foram inspecionados. Telas não foram alteradas.

## Teste manual pendente

1. No mapa/lista, filtrar por combustível e bandeira, com e sem localização;
   conferir raio, ordem por distância/preço e estabilidade ao recarregar.
2. No Feed, abrir o mesmo posto/produto e comparar preço atual com o topo do
   histórico. Conferir uma estação sem preço sem assumir gratuidade.
3. Alternar GNV e recarga elétrica: manter m³/kWh e não comparar unidades.
4. Com médias habilitadas, conferir a identificação ANP e a separação de
   preços observados. Conferir também a consulta sem estimativas.

O teste visual no site/celular e o deploy não fazem parte da validação já
executada. O site publicado ainda pode estar executando o código anterior.
