# Entradas e configuração operacional — Bloco 7

## Correções locais

`migrar_banco.py` da raiz era uma cópia desatualizada cujo cálculo de ROOT saía
do projeto. Agora encaminha para `back_end/scripts/migrar_banco.py`, preservando
argumentos, funcionalidades atuais (`--env-file`) e código de saída. Importar
qualquer entrada não executa migração. A implementação oficial continua única.

`back_end/scripts/processar_alertas.py` era outra implementação da rodada manual.
Agora encaminha argumentos para `executar_alertas.py --uma-rodada`, preservando
seu propósito legado de processamento. Para diagnóstico, use a entrada oficial
sem flags de processamento. Nenhum processo real da fila foi executado aqui.

O diagnóstico de configuração do conector registra somente os nomes de variáveis
envolvidas em `DatabaseConfigError.variaveis`. O executor publica esses nomes em
`variaveis_configuracao`, sem valores, URL, senha, SQL ou mensagem privada do
driver. Continuam as verificações de destino e de TLS/hostname.

## Comandos e diretórios

Dentro de `back_end`, usando a venv do backend:

```powershell
# Instalação específica, quando necessária; não requer o backend completo.
.\venv\Scripts\python.exe -m pip install -r requirements-alertas.txt

# Diagnóstico da fila: somente leitura, não gera avisos.
.\venv\Scripts\python.exe -B scripts/executar_alertas.py --banco NOME_EXATO_DO_BANCO

# Planejamento de migrações: somente leitura, não aplica DDL.
.\venv\Scripts\python.exe -B scripts/migrar_banco.py --dry-run --banco NOME_EXATO_DO_BANCO
```

De outro diretório, use caminhos absolutos para o Python e o script; os caminhos
internos são calculados por `__file__`, não pelo diretório atual. Exemplo:

```powershell
C:\litro_de_ouro\back_end\venv\Scripts\python.exe -B C:\litro_de_ouro\migrar_banco.py --help
```

Os comandos abaixo são **processamento**, documentados para futura operação
autorizada, não executados nesta entrega:

```powershell
.\venv\Scripts\python.exe -B scripts/executar_alertas.py --banco NOME_EXATO_DO_BANCO --uma-rodada --limite 100
.\venv\Scripts\python.exe -B scripts/executar_alertas.py --banco NOME_EXATO_DO_BANCO --continuo --intervalo 30
```

Agendamento é uma terceira responsabilidade: não é instalado por nenhum desses
diagnósticos. O wrapper `rodar_alertas_agendados.py` usa diagnóstico por padrão;
`ALERTAS_PROCESSAR=true` é uma decisão explícita de operação. No wrapper, a
variável de runtime é DATABASE_URL; o nome ALERTAS_DATABASE_URL identifica o
secret esperado pelo workflow, que é mapeado para DATABASE_URL.

## Dependências e configuração

`requirements-alertas.txt` permanece separado e inalterado: PyMySQL e
python-dotenv bastam para o executor e o processador atuais, que não inicializam
Flask. Os testes existentes validam a carga com dependências declaradas. Não
substituir pelo requirements completo nem atualizar todas as versões como
efeito colateral desta correção.

`BANCO.env.example`, `TRANSFERENCIA.env.example` e `.env.docker.example` são
referências de nomes e placeholders, não arquivos a copiar sobre o ambiente
existente. DATABASE_URL prevalece sobre DB_*; sem URL, todos os campos DB_HOST,
DB_PORT, DB_USER, DB_PASSWORD e DB_NAME são obrigatórios. DB_SSL_CA é opcional
quando a cadeia é confiável no sistema. TLS permanece obrigatório.

Não colocar credenciais backend em variáveis EXPO_PUBLIC_. Não copiar `.env`
para documentação, testes, build web ou artefatos. Diagnóstico seguro deve
mostrar nomes de campos ausentes/inválidos, nunca seus valores.

## Configurações externas pendentes

### GitHub

- Manter instalação pelo `back_end/requirements-alertas.txt` nos executores de
  alerta, com diretório e comandos coerentes com o checkout.
- Conferir mapeamento dos secrets existentes ALERTAS_DATABASE_URL e CA para
  variáveis do wrapper, além do banco esperado; não criados ou alterados aqui.
- Manter diagnóstico distinto de rodada e agendamento; não habilitar escrita
  ou cron para comprovar configuração.
- Integração Python da captura OSM está detalhada em `back_end/AUTOMACAO_OSM.md`.

Nenhum arquivo de `.github/workflows` ou configuração do GitHub foi alterado.

### Hospedagem

- Conferir as variáveis privadas de conexão, CA/TLS, banco e IDs administrativos
  no ambiente que executará o código. Não foram acessadas configurações externas.
- Publicação futura precisa considerar a política UTC e impedir mistura de
  workers antigos e novos sem revisão operacional; ver `datas_utc.md`.
- O executor contínuo requer processo gerenciado; o wrapper agendado não inicia
  um worker permanente. A escolha de hospedagem/agendamento continua pendente
  de operação autorizada, sem ativação automática nesta entrega.

## Validação executada

6 testes novos de encaminhamento/configuração, 9 de CLI de alertas, 5 de
configuração, 7 do wrapper agendado e 17 do executor aprovados (44 casos).
Incluem importação sem execução, argumentos/código de saída, ajuda a partir
de outro diretório, nomes de variáveis sem segredo e diagnóstico sem processar.
Pyright dos arquivos relacionados sem erros ou avisos.

Todos os testes usam dependências/conexões simuladas; nenhuma migração ou rodada
real foi executada. A regressão final e as verificações de navegador são
registradas separadamente no relatório dos blocos 5 a 8.
