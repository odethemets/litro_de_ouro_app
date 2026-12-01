# Operação do catálogo de eletropostos

## Finalidade e fonte

A carga cadastra estações de João Pessoa/PB e suas ofertas de recarga elétrica.
Estação é o local; disponibilidade confirma a oferta do produto; preço é um
registro observado separado. Esta operação não grava preços, Karma ou eventos
de preço. `referencia_kwh` e `preco_inicial_admin` da fonte não viram preços.

Fonte preservada: `back_end/scripts/eletropostos_joao_pessoa_seed.json`, 12 itens.
SHA-256 dos bytes:
`ea1a36aaea5f821cf41fb955be772f40a4fe984a1637fb3ce8e87e4f89a3e82f`.
O hash identifica o arquivo aprovado; não comprova disponibilidade em tempo real.

O importador usa `horario_funcionamento VARCHAR(50)`. Abrevia somente os dois
horários aprovados dos shoppings e mantém `horario_fonte_original` fora das
colunas enviadas ao banco. Outros textos extensos são recusados.

## Prévia, aplicação e auditoria

Execute dentro de `back_end`, usando o ambiente virtual e a configuração local.
Não imprima `.env`, URLs de conexão ou credenciais. Não utilize SQL nem
importadores legados. O destino esperado é `litro_de_ouro`, admin `30001`.

Escolha nomes novos para todos os arquivos abaixo:

```powershell
.\venv\Scripts\python.exe -B scripts/importar_catalogo_eletropostos.py --banco litro_de_ouro --admin-id 30001 --plano relatorios/previa-NOVA.json
Get-FileHash -Algorithm SHA256 relatorios/previa-NOVA.json
```

Leia a prévia: fonte, destino, versão, identidade de cada estação, horários,
decisões e estados anteriores. Confira o hash dos bytes e o prazo de 24 horas.
Não escolha uma prévia apenas por ser a mais recente. Não edite o plano:
qualquer correção exige uma nova prévia. IDs antigos do JSON não são usados
para inserir estações; a identidade é `mapbox_id`, e o banco gera o ID numérico.

Após autorização de gravação, use o hash conferido:

```powershell
.\venv\Scripts\python.exe -B scripts/importar_catalogo_eletropostos.py --banco litro_de_ouro --admin-id 30001 --plano relatorios/previa-NOVA.json --sha256 HASH_CONFERIDO --backup relatorios/backup-NOVO.json --relatorio relatorios/aplicacao-NOVA.json --aplicar
```

A aplicação reconstrói e compara o plano na transação antes de gravar. Recusa
estações divergentes, preserva ofertas existentes, inclusive disponibilidade
negativa, e salva o estado anterior antes dos INSERTs. O backup cobre o escopo
da carga, não é um backup completo do TiDB. Não emite DDL.

Auditoria após aplicação confirmada:

```powershell
.\venv\Scripts\python.exe -B scripts/auditar_catalogo_eletropostos.py --aplicacao relatorios/aplicacao-NOVA.json --relatorio relatorios/auditoria-NOVA.json
```

O auditor usa conexão de leitura e reutiliza a barreira SELECT de
`auditar_cargas_seed.py`. Compara cada chave com o ID do relatório, os dados da
fonte normalizada, horários, oferta e unidade. Registra preços encontrados sem
alterá-los nem atribuir sua autoria à carga. Consulta também o serviço usado
pelo catálogo, com o filtro de recarga e o limite de 500 do endpoint atual.
Não substitui conferência humana do endereço e funcionamento físico.

## Erros e commit incerto

Não repita automaticamente uma aplicação após erro. Consulte `status`, `etapa`,
`codigo_mysql`, `commit_tentado` e `commit_confirmado`. Mensagens privadas do
driver não são publicadas.

- `interrompido` antes do commit: diagnostique a causa e confira o estado antes
  de decidir por outra tentativa.
- `resultado_incerto`: não repita a carga. Consulte somente por chave externa,
  compare prévia e backup e documente os IDs reais e ofertas encontrados.
- `aplicado_relatorio_pendente`: o commit foi confirmado. Recupere a documentação
  com consultas; não reaplique para tentar produzir outro relatório.

O auditor pós-aplicação exige relatório confirmado. Na ausência dele, faça a
reconciliação somente de leitura e documente explicitamente a origem recuperada
do mapeamento, sem inventar confirmação de commit.

## Resultado real em 01/12/2026

Aplicação confirmada pelo importador: **12 estações novas, 0 já existentes,
12 ofertas novas e 0 preços inseridos**. Auditoria: 12/12 conferidas, sem
divergências, todas com oferta manual positiva e unidade kWh. Nenhum preço
existente foi encontrado nessas estações no instante da conferência.

Arquivos preservados em `back_end/relatorios/`:

- `eletropostos-plano-20261201-161116-913.json`;
- `eletropostos-backup-20261201-161116-913.json`;
- `eletropostos-aplicacao-20261201-161116-913.json`;
- `eletropostos-auditoria-20261201-161116-913.json`;
- `eletropostos-rota-20261201-161116-913.json`.

SHA-256 da prévia aplicada:
`298db5902a3fabce4ce961abb103b86e3fa808a554ecb9165d001f23e07f4740`.

| ID real | Estação |
| --- | --- |
| 30001 | Joy Energy Manaíra |
| 30002 | LB CargaSolar - Eletroposto |
| 30003 | Estação Zon Charge Costa e Silva |
| 30004 | Eletroposto Posto Pichilau (Corredor Verde) |
| 30005 | Eletroposto Rodovia Mário Covas (BR-101) |
| 30006 | Estação de Carregamento VAPT |
| 30007 | Eletroposto Av. Camilo de Holanda |
| 30008 | Estação Sinapse Solar (Viella Móveis) |
| 30009 | Eletroposto PG Prime João Pessoa |
| 30010 | Estação Tupi BR-230 (Cristo Redentor) |
| 30011 | Eletroposto Mangabeira Shopping |
| 30012 | Eletroposto Manaíra Shopping |

São IDs da tabela `postos`; a conta administrativa 30001 pertence a `usuarios`.
Os números foram lidos do banco, não fixados pelo importador.

Validação acumulada desta operação: 29 testes do importador, 25 de catálogo e
rotas, 22 do auditor legado e 6 do novo auditor aprovados (82 testes distintos).
Pyright do importador/catálogo e do novo auditor/testes sem erros ou avisos.
Os seis testes novos foram repetidos após ajustar as anotações de tipos.

## Integração e verificações manuais pendentes

O frontend usa `GET /postos`, inclusive em
`front_end/src/contexts/FiltrosPostosContext.tsx`. A rota usa
`services/catalogo_postos.py` e não precisa de um servidor adicional para
ser testada com o cliente Flask.

O cliente Flask local executou a rota real com banco real e conexões de leitura,
filtro `combustiveis=recarga_eletrica&referencia=recarga_eletrica`, com
`incluir_estimativas=0` e `1`. Ambas responderam HTTP 200 com as 12 estações
esperadas, unidade kWh, preço nulo e nenhuma estimativa apresentada como tarifa.
Não houve servidor iniciado, migração, commit Git, push ou deploy.

Ainda não foi executado teste visual no site publicado ou navegador do celular.
Verifique nesses clientes:

1. Recarregar a consulta e selecionar Recarga Elétrica.
2. Conferir as estações no mapa/lista, nomes, endereços e horários.
3. Confirmar a unidade kWh e ausência de tarifa observada, sem tratar como zero
   ou gratuito. Referências médias não devem aparecer como preços observados.
4. Trocar o produto de referência e confirmar que R$/L e R$/kWh não são
   comparados entre si.
5. Conferir os detalhes dos dois shoppings, especialmente os horários de domingo.

Um deploy diferente deste checkout ou uma API apontando para outro banco precisa
de diagnóstico próprio. A conferência local não comprova o estado do frontend
publicado nem a disponibilidade física atual dos carregadores.
