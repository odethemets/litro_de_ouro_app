# Eletropostos e fontes OSM — 3 de dezembro de 2026

Continuação posterior: [guia e revisão das pendências](../2026-12-03-continuacao/RELATORIO.md)
registra cinco cadastros adicionais, uma correção de pino e as pendências atuais.
Os números abaixo descrevem a rodada anterior.

Foram cadastrados **sete eletropostos e sete ofertas de recarga** no TiDB
`litro_de_ouro`, com backup anterior, transação e hash da prévia revisada.
O catálogo passou a 87 estabelecimentos, dos quais 32 eletropostos.
Os sete aparecem na API pública de produção. Nenhum preço observado,
evento de preço ou Karma foi criado por esta carga.

| ID no TiDB | Estação | Complemento publicado utilizado |
|---|---|---|
| 90001 | Sinapse — The Poke | Horário |
| 90002 | Actimove — João Pessoa | Horário |
| 90003 | Cond Palazzo Milleluci | Tarifa externa para revisão de completude |
| 90004 | VAPT — Escola Luz Unidade II | Horário e tarifa externa |
| 90005 | Ative Charge — Mercado da Hora | Horário, tarifa externa e potência |
| 90006 | GS Paratibe | Horário e tarifa externa |
| 90007 | Flash Recarga — Krika Cosméticos | Horário e tarifa externa |

As tarifas publicadas servem à conferência da fonte; não viraram preços de
usuários ou estimativas no catálogo. Endereço e coordenadas vieram da página
principal, sem geocodificação por suposição. Ambas as fontes publicam acesso
público para esses sete locais, inclusive o condomínio e a escola. Isso é
informação de diretório, sem promessa de disponibilidade em tempo real.

## Fontes e prevenção de duplicatas

A planilha original de 105 linhas foi preservada. Foram feitas capturas atuais
das 105 páginas Carregados e de 147 páginas Vatts, com HTTPS, limites de tamanho,
duas consultas concorrentes e consulta de robots.txt. O parser não executa os
scripts das páginas. A lista adicional não foi tratada como carga pronta.

O parser complementar usa o JSON-LD do estabelecimento e o horário publicado
da estação alvo. A origem de cada campo, URL, data e SHA-256 estão em
[eletropostos.json](eletropostos.json). São diretórios comunitários, sem afirmar
validação independente do operador. Texto de estações vizinhas não completa
lacunas. Divergências de endereço ou tarifa, identidade múltipla, acesso
restrito e fonte vencida impedem o aproveitamento do complemento.

A comparação inclui o catálogo inteiro, inclusive registros antigos sem
cidade/UF preenchidos. Identificador já conhecido prevalece sobre vizinhos;
mesmo endereço com coordenadas muito divergentes fica pendente. Nome de rede
sozinho não comprova identidade. A abreviação de horários depende do texto
publicado atual, sem substituir um horário novo por um valor antigo associado
ao ID.

Depois da aplicação, a prévia repetida encontrou **zero inserções, 22 registros
já cadastrados, 76 incompletos e sete identidades ambíguas**. A auditoria
conferiu os sete registros e uma oferta de recarga por registro; nenhum
identificador externo duplicado foi encontrado no banco. As 83 pendências,
com os motivos e correspondências, estão em [pendencias.json](pendencias.json).

As duas unidades BYD Parvi permanecem bloqueadas: os endereços Carregados
divergem do [site oficial da Parvi](https://www.parvibyd.com.br/quem-somos).
O cadastro PG Prime também continua ambíguo; a
[fonte oficial](https://www.pgprime.com.br/fale-conosco/contato) confirma
Epitácio Pessoa 2060, enquanto a outra página indica 2080 e coordenadas
distantes do registro existente. Nenhuma dessas divergências foi resolvida
escolhendo um ponto por conveniência.

Do arquivo local com quatro fichas Vatts, Mercado da Hora pôde ser completado
com endereço real de outra fonte. Anjos Colchões Parnamirim, GVCar Multimarcas
e JampaConect continuam sem horário publicado. O arquivo local foi preservado.

## OSM

A [lista documentada de instâncias públicas](https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances)
foi conferida. Os padrões passaram a VK global e Dresel América do Sul,
compatíveis com a área consultada. Endereços legados continuam aceitos por
configuração explícita; FOSSGIS deixou de integrar o fallback rotineiro do app
em respeito à política publicada. Private Coffee permanece candidato
documentado, mas a resposta recebida nesta sessão não era JSON válido e foi
rejeitada. Uma falha desse tipo não é tratada como fonte validada.

A captura municipal real no Windows por VK retornou HTTP 200, HTTP/1.1 e TLS
verificado, em 15,65 segundos, com 88 locais. A data-base é
**2026-12-03T19:15:32Z** e o SHA-256 é
`0514d835707b305271f0426653109ebf0da151b73a09a49c5dc4a7d3f49219fc`.
A captura regional também foi validada, em 2,10 segundos; sua data-base
**2026-12-01T20:58:13Z** foi mantida, sem apresentá-la como atualização de hoje.
Sua procedência e hashes estão em [osm.json](osm.json).

O plano VK resultou em zero estabelecimentos novos e cinco atualizações de
disponibilidade: etanol no posto 35; etanol/diesel nos postos 53 e 54.
Os cinco ajustes foram aplicados com backup. A repetição da mesma fonte propôs
**zero ajustes e zero inserções**. As nove ambiguidades OSM foram preservadas.
Não houve alteração de preços, precedência manual, cron ou timeouts.
A antiga negação CONNECT403 do ambiente do agente não foi usada como prova
de indisponibilidade do Overpass ou de bloqueio no runner.

## Verificação e publicação

Os resultados automatizados, a auditoria do catálogo e a leitura da API estão
em [verificacao.json](verificacao.json). Backups e capturas integrais ficam
fora do Git; este diretório contém somente evidências públicas selecionadas.
As credenciais existentes não foram alteradas nem incluídas no commit.
Foram aprovados 846 casos unittest e dois scripts de assertivas em 62 arquivos;
o Pyright analisou 178 arquivos com zero erros e zero avisos.

Os dados já estão visíveis em produção. A configuração da captura utilizada
pelos workflows será aplicada pelo código enviado à `main`, sem exigir novo
secret ou mudança de cron. Não há nova configuração obrigatória de
Render/TiDB para esses cadastros.

A [CI 47189449852](https://github.com/odethemets/litro_de_ouro_app/actions/runs/47189449852)
aprovou backend, frontend (316 casos), tipos, lint e exportação. A
[operação OSM 47189464736](https://github.com/odethemets/litro_de_ouro_app/actions/runs/47189464736)
também terminou com sucesso, sem escrita. O VK respondeu 504; o fallback Dresel
respondeu 200 em 1,51 segundo, com TLS verificado e a mesma fonte regional
arquivada nesta auditoria. A prévia propôs zero ajustes adicionais. Os hashes
e a data-base original estão em [runner-github.json](runner-github.json).
Os agendamentos OSM já estavam ativos; suas variáveis, limites e cron foram
preservados. A falha transitória do VK não foi tratada como indisponibilidade
mundial do serviço.

As pendências restantes dependem de informação publicada suficiente e coerente:
horários, tarifas, bairro, acesso público ou identidade física. Não foram
preenchidas por estimativa. Testes humanos e de aparelho ficam fora deste bloco.
