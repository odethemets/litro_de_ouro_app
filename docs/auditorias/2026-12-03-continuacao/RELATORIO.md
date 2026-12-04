# Manutenção e continuação da revisão de fontes

Continuação posterior: [novas fontes para as 76 pendências](../2026-12-03-novas-fontes/RELATORIO.md).
As contagens abaixo registram o estado desta rodada anterior.

O [guia de uso e manutenção do aplicativo](../../GUIA_MANUTENCAO.md) foi criado
antes desta rodada de cargas. Reúne acompanhamento, uso administrativo, testes,
fontes, fotos, retenção, publicação e recuperação. O guia OSM foi alinhado à
preservação do cron: diagnósticos não devem antecipar a agenda para simular uma
execução automática.

Esta rodada cadastrou **cinco estações e cinco ofertas de recarga**, corrigiu
o pino de um estabelecimento existente e evitou duas duplicatas adicionais.
O TiDB contém 92 estabelecimentos, dos quais 37 eletropostos. A API pública
retornou 200, exibiu as cinco estações novas e o pino corrigido. Nenhum preço
observado, evento de preço ou Karma foi criado por estas operações.

## Estações confirmadas

| ID real no TiDB | Estação | Complementos utilizados |
| --- | --- | --- |
| 120001 | VAPT Reuel Pet Shop | Endereço e horário do operador |
| 120002 | VAPT Bancários Grill | Endereço e horário do operador |
| 120003 | VAPT Tião Auto Center | Endereço e horário do operador |
| 120004 | VAPT BemConecta | Endereço/horário do operador e tarifa publicada no Vatts |
| 120005 | VAPT Clinic Allure | Endereço/horário do operador e tarifa publicada no Vatts |

As tarifas servem à revisão de completude, sem virar preços de usuários. Os
dados originais e a origem por campo estão em [carga.json](carga.json).
Os conectores e as potências permanecem como informação publicada nas fontes,
sem alegação de telemetria ou de inspeção física do equipamento.

A fonte nova é o [mapa público oficial da VAPT](https://vaptrecarga.com.br/),
cujo HTML referencia um [JSON de estações](https://vaptrecarga.com.br/wp-content/themes/vapt/assets/data/stations.json?v=1795096971).
São 173 locais, 21 em João Pessoa. A geração declarada em **19/11/2026** foi
mantida; a consulta de 03/12 não transformou esses dados em disponibilidade ao
vivo. Capturas Carregados e Vatts da rodada anterior foram reaproveitadas dentro
da validade, com bytes, datas e hashes originais preservados.

O parser oficial confere domínio/caminho, hash, datas, município, endereço,
horário e identidade por nome distintivo e posição até 60 m. A escolha precisa
ser única e a rede publicada não pode ser conflitante. Não executa os scripts
da página. A prioridade do endereço/horário do operador é registrada
explicitamente, junto dos valores anteriores. Não infere tarifas nem apaga uma
restrição de acesso publicada pela fonte principal.

A comparação de endereços também passou a reconhecer abreviações usuais,
município/UF em formatos equivalentes e CEP separado. A omissão de “Rua” em
uma ficha não é divergência quando nome e número coincidem; números ou
logradouros distintos continuam sujeitos à barreira de conciliação.

## Cadastro existente e pino corrigido

**Intense Body Center** corresponde ao cadastro 30006, na Av. Piauí, 623. O
endereço publicado pela VAPT permitiu reconhecer o estabelecimento e evitar
uma nova inserção. O cadastro existente não foi sobrescrito.

**Grupo Centry**, na Av. Camilo de Holanda, 670, corresponde ao cadastro manual
30007. O operador e o Carregados publicam pontos separados por cerca de dois
metros; o pino antigo estava aproximadamente 561 m afastado. Somente latitude e
longitude foram corrigidas para o ponto publicado pelo operador, preservando
ID, nome, endereço, marca, horário, ofertas, preços, Karma e vínculos. A prévia,
o backup e a transação foram conferidos; a repetição propôs zero ajustes.
As coordenadas e a proveniência estão em [pino.json](pino.json).

O reconciliador recusa outro município, tipo diferente de eletroposto manual,
logradouro/número divergentes, deslocamento superior ao limite, fonte associada
a outro cadastro, prévia vencida ou estado alterado. Se a confirmação do commit
se perder, registra resultado incerto, conserva o backup e não repete a aplicação.

## Situação das 83 pendências

Depois dos cinco cadastros e das duas duplicatas reconhecidas, **76 linhas
continuam sem condições de nova carga**: 70 incompletas ou não elegíveis e seis
com identidade física ambígua. A prévia repetida reconheceu 29 linhas já no
catálogo e propôs zero inserções. As decisões e o que falta em cada linha estão
em [pendencias.json](pendencias.json).

A lista inclui nove locais sem confirmação de acesso público e quatro inativos
ou em manutenção. Esses 13 não foram publicados como recarga pública disponível.
Nos demais casos faltam horários, tarifas, bairro ou conciliação de endereço e
identidade. Dados de hotel, loja ou suporte não foram transformados em horário
do carregador. Ausência de tarifa não foi convertida em gratuidade.

Foram consultadas também as fontes oficiais
[Ecocarga](https://ecocargamobi.com.br/estacoes-ecocarga/),
[UPZZ](https://upzz.com.br/), [Joy Energy](https://joyenergy.com.br/unidades/) e
[Ative Charge](https://ativecharge.com.br/). Elas confirmam parte da rede ou dos
estabelecimentos anfitriões, sem fornecer todos os campos ausentes. Os limites
de uso e hashes das capturas estão em [fontes.json](fontes.json).

As divergências BYD Parvi, PG Prime e Manaíra não foram resolvidas escolhendo
um endereço ou um centro de mapa por conveniência. Uma página oficial também
pode conter um mapa incorporado incoerente; isso exige conciliação, não autoriza
deslocar o cadastro. Perfis externos que a ferramenta não conseguiu ler não
foram considerados inexistentes nem usados como confirmação.

## Situação das nove ambiguidades OSM

Cinco objetos não possuem `name` válido e não correspondem a identificador já
cadastrado. Eles passaram de ambíguos para **ignorados sem nome**, sem inventar
identidade, fundir objetos ou apagar registros. Identificadores já conhecidos
continuam preservados, inclusive quando a fonte omite o nome.

Os quatro objetos nomeados restantes são os pares **Master Gás / BR** e
**Posto A Gauchinha / Posto Fanmah**. Foram consultadas geometrias OSM e a
[plataforma municipal Combustível Seguro](https://combustivelseguro.joaopessoa.pb.gov.br/).
O Procon confirma Mastergás e Pichilau–Gauchinha como estabelecimentos, mas a
consulta não conciliou os objetos físicos próximos. Fanmah não retornou
resultado na busca por nome; isso não comprova fechamento ou renomeação.
Esses quatro objetos permanecem sem nova inserção. Evidências em [osm.json](osm.json).

Uma captura municipal nova por VK retornou HTTP 200, HTTP/1.1 e TLS verificado,
com 88 locais. Sua data-base é **2026-12-03T20:35:49Z** e o SHA-256 é
`b5158e2315a21374367c433ca369c72a2839bee8cc8922504bcae795ba844f9c`.
A consulta de geometrias pela instância regional tem data-base de 01/12,
registrada separadamente. Não foi apresentada como dado municipal mais recente.

Cinco ofertas existentes de etanol/diesel foram verificadas na data-base nova;
seus valores positivos foram preservados. Houve backup antes da aplicação.
A repetição propôs zero ajustes e zero novos estabelecimentos. O relatório
municipal terminou com 55 existentes, quatro ambíguos e 29 ignorados.
Cron, timeouts, precedência manual e credenciais foram preservados.

## Verificação e limites

Foram aprovados **869 casos unittest e dois scripts de assertivas**, em 64
arquivos. O Pyright analisou 183 arquivos, com zero erros e zero avisos.
A auditoria conferiu 5/5 estações, cada uma com uma oferta de recarga e nenhum
preço observado criado pela carga. Nenhum identificador externo duplicado foi
encontrado. Os resultados estão em [verificacao.json](verificacao.json).

Uma primeira consulta pública expirou em 20 segundos durante a retomada do
serviço; a leitura posterior retornou 200 usando os mesmos limites. Não houve
ampliação de timeout como solução. Backups, credenciais e capturas integrais
permanecem fora do Git; apenas evidências públicas selecionadas integram esta
auditoria.

Não há novo secret ou configuração externa obrigatória para estes importadores.
Os casos restantes exigem informação pública suficiente e coerente do operador
ou outra fonte identificável. Esta rodada não declara todas as pendências
resolvidas e não substitui a homologação humana do uso do aplicativo.
