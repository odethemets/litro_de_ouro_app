# Novas fontes para as 76 pendências e quatro ambiguidades OSM

Esta rodada cadastrou **uma estação e uma oferta de recarga**, sem criar preços
observados, eventos de preço ou Karma. O TiDB contém 93 estabelecimentos, dos
quais **38 eletropostos**. A auditoria conferiu o cadastro, a oferta e sua presença
no catálogo. A repetição da mesma carga propôs **zero inserções**, reconhecendo
30 linhas já cadastradas. A API pública retornou HTTP 200 e exibiu o novo local
uma única vez, sem preço observado.

O cadastro confirmado é **Ative Charge – Academia 153 – João Pessoa/PB**, ID
real **150001**, na Rua Maria Lívia Alves Coelho, 14, Muçumagro. A fonte principal
publica nome, endereço, coordenadas, acesso público, conector e potência; o
[Vatts](https://vatts.com.br/eletropostos/pb/joao-pessoa/ative-charge-academia-153-joao-pessoa-pb/)
publica horário 24h, e a
[ficha rotas.ninja](https://rotas.ninja/carregador/3211071782-ative-charge-academia-153-joao-pessoa-pb-7-2196387-34-8332819)
publica tarifa de R$ 1,69/kWh. Essa tarifa serviu à revisão de completude e não
virou preço de usuário. O endereço de coordenadas escrito nos diretórios não
substituiu o logradouro da fonte principal.

A prévia aplicada tem SHA-256
`ba67caf91c3a2bac68595f8910da0c63b5c4566595ccac1da3bfcb48793a07b7`.
A aplicação reconstruiu o plano na transação e salvou backup antes da escrita.
Dados e proveniência por campo estão em [carga.json](carga.json).

## Nova fonte complementar

A [lista municipal rotas.ninja](https://rotas.ninja/carregadores/joao-pessoa-pb)
permitiu selecionar 63 fichas relevantes; a ficha Academia 153 foi consultada
separadamente. Cada captura preserva URL, data e hash dos bytes, com TLS e
limite de 3 MiB. A coleta utilizou no máximo três leituras simultâneas. Os
diretórios não foram apresentados como fontes independentes: podem compartilhar
cadastros e integrações de operadores.

O novo parser lê exclusivamente o JSON publicado na ficha, confere hash,
domínio, identificador, coordenadas, estado da estação, moeda e consistência da
tarifa. Não executa JavaScript. O seletor offline compara nome e posição até
60 m, mantém as barreiras de endereço e tarifa e recusa múltiplas identidades.
O acesso público precisa estar explícito na fonte principal. Restrição de
acesso, indisponibilidade e divergências não são apagadas pelo complemento.

Foram encontradas fichas com texto “Todos os dias 24h” e `open247=false`.
Esses horários não foram utilizados. A tarifa pode complementar outro campo
quando sua própria publicação é consistente; a proveniência registra os campos
ignorados. No cadastro 150001, o horário veio do Vatts. Não se deduziu horário
do nome da estação, da loja, de suporte ou de disponibilidade momentânea.

O seletor preparou cinco complementos. SmartSun e Viella continuam sem horário
utilizável; UPZZ Costa do Sol continua com identidade física ambígua; Volvo
Sam's Club já corresponde ao catálogo. Somente Academia 153 reuniu completude e
ausência de duplicata. As capturas e decisões estão em [fontes.json](fontes.json).

As capturas Carregados, Vatts e VAPT da rodada anterior foram reaproveitadas
dentro do limite de 48 horas, preservando suas datas e hashes originais.
Consulta nova de outro diretório não tornou antigas capturas novas.

## Investigação oficial das quatro ambiguidades OSM

A [documentação oficial da ANP](https://www.gov.br/anp/pt-br/centrais-de-conteudo/paineis-dinamicos-da-anp/paineis-dinamicos-do-abastecimento/painel-dinamico-de-relatorio-de-revenda)
apresenta a API pública de revendedores. O recorte João Pessoa/PB retornou HTTP
200, **122 registros em uma página**, com paginação conferida. Seu SHA-256 é
`9367a472561f494ff0d1307197b0400f169c16eb13088919e928b379cdd36341`.

- MasterGás, CNPJ 01.420.327/0002-66: Av. Epitácio Pessoa, 3313, Tambauzinho;
  coordenada obtida em 28/08/2026, cerca de oito metros do nó OSM Master Gás.
- Epitácio Pessoa, CNPJ 47.306.638/0001-19: Av. Presidente Epitácio Pessoa, 3280,
  Miramar; coordenada obtida em 14/11/2018, próxima do polígono BR.
- Pichilau/Gauchinha, CNPJ 11.601.184/0002-42: Rua Luiz Carlos Crispim Pimentel,
  631, Costa e Silva; coordenada obtida em 02/08/2023, cerca de 99 m do nó
  A Gauchinha.
- O CNPJ associado a Fanmah no
  [levantamento histórico do Procon-PB](https://static.paraiba.pb.gov.br/2018/05/Procon-PB-Combust%C3%ADveis.pdf),
  06.299.899/0001-71, consta na consulta ANP como JS Comércio
  de Combustível e Derivados de Petróleo, na BR-230, 1000. Sua coordenada de
  23/01/2018 fica aproximadamente 1,25 km do nó A Gauchinha. O outro CNPJ
  pesquisado, 24.828.887/0002-50, não retornou dados; isso não comprova fechamento.

Todas essas coordenadas ANP estão marcadas como **posição geográfica não
validada**. A consulta é recente; as datas de obtenção foram preservadas.
Os cadastros ajudam a separar nomes e endereços, mas não confirmam de forma
definitiva a associação atual de cada objeto físico OSM. O
[site oficial MasterGás](https://www.mastergas.com.br/joao-pessoa-pb/)
confirma o endereço 3313; suas coordenadas na URL do mapa representam centro e
viewport e não foram tratadas como marcador validado.

Os pares **Master Gás/BR** e **A Gauchinha/Fanmah** permanecem sem nova inserção,
fusão, renomeação ou reposicionamento. A consulta somente leitura não encontrou
cadastros próximos no TiDB. Nenhuma captura municipal OSM nova foi produzida
nesta rodada: a fonte municipal anterior permanece identificada por seu hash e
data-base originais. Evidências e limites estão em [osm.json](osm.json).

O mapa público oficial Tupi também foi investigado a partir do site institucional.
A API utilizada pelo mapa retornou HTTP 403 neste ambiente; a busca normal pela
interface pública não retornou estação. Isso não comprova inexistência de
estações ou indisponibilidade mundial. Não houve login, uso de credenciais ou
contorno da recusa.

## Pendências e verificação

Restam **75 linhas**: 69 incompletas ou não elegíveis e seis com identidade
ambígua. Continuam pendentes informações de horário, tarifa, bairro, acesso,
disponibilidade ou conciliação de endereço/identidade. As decisões individuais
e o que falta em cada linha estão em [pendencias.json](pendencias.json).
As quatro ambiguidades OSM também permanecem abertas.

Foram executados **883 casos unittest e dois scripts de assertivas**, em 65
arquivos. Duas suítes encontraram bloqueio de hardlinks no sandbox Windows;
os retestes isolados com a permissão necessária passaram. Os 14 casos do novo
parser também passaram. O Pyright analisou 186 arquivos, com zero erros e avisos.
Não foi alterado código de infraestrutura para contornar a restrição de teste.

A primeira chamada de saúde expirou em 20 segundos no despertar do serviço
gratuito; prontidão e catálogo responderam 200. A repetição respondeu 200 nas
três rotas usando exatamente os mesmos limites de 8/20 segundos. Resultados em
[verificacao.json](verificacao.json).

Cron, flags, timeouts, TLS, credenciais e configurações externas foram
preservados. Não há novo secret obrigatório. Capturas integrais e backups ficam
fora do Git; somente evidências públicas selecionadas integram este relatório.
O [guia de manutenção](../../GUIA_MANUTENCAO.md) inclui o novo procedimento.
