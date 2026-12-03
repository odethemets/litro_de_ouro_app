# Litro de Ouro — pendências para apresentação e testes no celular/web

> Atualização posterior autorizada: [idempotência, paginação, retenção e publicação](../2026-12-02-idempotencia-paginacao-retencao/RELATORIO.md).

> Auditoria histórica. A conciliação resolveu a divergência de tipos, e uma nova
> execução corrigiu favoritos, lint, build, mapa, efeitos da exclusão de conta e
> Karma administrativo: [relatório das correções](../2026-12-02-correcoes-221002/RELATORIO_CORRECOES.md).
> Essas correções locais não marcam a homologação física ou implantação como feitas.

Referência: 02/12/2026. Destinatário técnico: Codex. Escopo escolhido pelo usuário: apresentação e testes no celular/web. Esta revisão não implementa correções nem autoriza publicação ou alterações de dados reais.

## Conclusão

A base funcional está implementada e as verificações automatizadas passaram. Ainda falta demonstrar os fluxos completos no ambiente escolhido, com celular, navegador, contas de teste e permissões reais. Compilação e testes simulados não permitem declarar essa homologação concluída.

Para essa entrega, a prioridade é preparar uma versão coerente e executar o checklist. Os ajustes menores e os riscos para uma futura abertura ao público estão separados abaixo; não há indicação para reescrever os blocos já entregues.

## Versões e evidências

- Cópia local: `75faacd52abb2cbc284e97a751c4c983a1c36ec8`, com alterações locais anteriores desta sessão, principalmente OSM.
- `main` remoto observado: `56d2cdafdba3ac8c83ed098bd073a5806dadba13`, 20 commits à frente do HEAD local. A referência local `origin/main` estava desatualizada. Não foi executado pull, reset ou descarte de alterações.
- As diferenças remotas examinadas concentram workflows, verificadores, tipagem de testes, OSM e documentação. As correções remotas de tipagem não devem ser reimplementadas sobre a cópia antiga.
- Frontend local: **299 testes aprovados**, TypeScript aprovado, `expo lint --no-cache` aprovado e exportação web com API HTTPS aprovada.
- Backend local: **758 casos unittest em 49 suítes, mais 2 scripts de assertivas**, aprovados. Dois arquivos inicialmente encontraram restrição de hardlink do sandbox Windows; suas reexecuções fora dessa restrição passaram. Não somar as reexecuções ao total.
- CI remoto: [execução 46800903478](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46800903478), aprovada no SHA remoto acima. Mesmos totais de testes; Pyright remoto com **0 erros e 3 avisos** relativos a `openpyxl` opcional. Pyright da cópia local antiga apresenta 88 erros em testes/helpers já corrigidos no remoto.
- O comando mais amplo `eslint . --no-cache` encontrou cinco usos de `__dirname` sem configuração de global em testes CJS. O comando oficial Expo passou; isso não constitui falha do lint da CI.
- A API pública respondeu HTTP 200 em `/health/live` e `/health/ready`. Isso não verifica login, todas as migrações ou os provedores externos.
- Não foram exercitados login real, GPS, câmera, microfone, envio de e-mail, Gemini, Dropbox, exclusão de conta ou gravações no TiDB nesta auditoria.
- Logs e resultados estão nesta pasta. `preservacao.json` registra a comparação dos hashes dos fontes no início/fim da auditoria.

## Ordem de execução para a apresentação

P0 significa necessário para uma demonstração confiável. P1 significa necessário para apresentar o respectivo recurso. P2 pode ser programado depois, sem apresentar como homologado aquilo que ainda não foi exercitado.

| Ordem | Prioridade / tipo | Trabalho necessário | Critério de conclusão |
| --- | --- | --- | --- |
| 1 | P0 — manutenção da cópia | Conciliar o workspace com a versão remota aprovada, preservando e comparando o diff local do OSM e os arquivos não rastreados. | HEAD, alterações preservadas e versão a demonstrar identificados; testes adequados aprovados nessa versão. Não usar reset destrutivo. |
| 2 | P0 — configuração | Definir a URL web HTTPS e o modo de execução no celular; conferir API, rede, sessão e configuração de mapa nesse ambiente. A configuração local usa HTTP e não é loopback; não foi demonstrado que esteja inacessível. | Celular e navegador abrem a versão escolhida, fazem login e carregam catálogo/mapa. A exportação HTTPS desta auditoria não altera o `.env.local` nem publica um site. |
| 3 | P0 — preparação | Separar duas contas comuns e uma administrativa, postos compatíveis e fotos/dados de teste. Confirmar e-mail de acesso/recuperação se esses fluxos fizerem parte da apresentação. | Roteiro reproduzível com contas disponíveis, sem depender de dados pessoais do público ou alterar preços reais para simular resultados. |
| 4 | P0 — somente teste | Executar cadastro de preço, lote, voto/troca de voto e troca de conta, incluindo GPS normal, negativa de permissão e falha de rede. | Dados corretos após recarregar; ausência de voto herdado entre IDs e de comprovante herdado entre contas/postos; comportamento de envio incerto compreensível. |
| 5 | P1 — somente teste | Homologar busca por texto/voz, leitura do totem, serviços, favoritos/alertas e referência ANP que serão apresentados. | Fluxos completos com os provedores e permissões reais no ambiente de homologação. Aprovar ou registrar claramente a limitação de cada recurso. |
| 6 | P0 — somente teste | Revisar aparência e acessibilidade no celular e web, depois ensaiar a apresentação completa. | Mapa visível, fonte ampliada, temas, teclado, rolagem, foco e navegação utilizáveis; nenhuma falha crítica no roteiro. |

O [checklist de homologação](CHECKLIST_HOMOLOGACAO.md) detalha os cenários. Nenhuma caixa foi marcada com base apenas em testes unitários.

## Correções identificadas e decisões técnicas

### Ajustes pontuais — P2 para esta apresentação

1. **Texto contraditório dos favoritos.** `front_end/src/screens/Configuracoes/index.tsx:46` diz que ficam no dispositivo; a tela também informa que ficam na conta, compatível com a implementação. Ajustar o primeiro texto e conferir a troca de conta.
2. **Escopo do ESLint para testes CJS.** Configurar os globais Node no escopo dos testes, preservando as regras do aplicativo. Ocorrências: `cadastro-preco-http.test.cjs:8`, `datas.test.cjs:8`, `navegacao-externa.test.cjs:8`, `precos-lote.test.cjs:11` e `voz-busca.test.cjs:9`, em `front_end/tests`. Aceite: comando amplo aprovado sem desabilitar globalmente `no-undef`.

### Riscos que exigem decisão/correção antes de uso público

3. **Exclusão de conta e efeitos dos votos — P1 antes de oferecer esse fluxo ao público.** A rota `back_end/app/rotas/conta.py:419` apaga o usuário; o schema de referência elimina seus votos por cascata. `back_end/app/rotas/votos.py:70` mantém efeitos acumulados em `confianca_score` e Karma do autor do preço, sem compensação na rota de exclusão examinada. Se uma conta que votou for apagada e o preço de outro autor permanecer, as contagens podem deixar de corresponder aos efeitos acumulados. Evidência estática; não foi reproduzida em TiDB, e a política desejada ainda precisa ser definida. Criar teste com duas contas e schema equivalente ao ambiente, decidir entre preservar a avaliação de forma apropriada ou compensar seus efeitos e implementar atomicamente. Para a apresentação, evitar demonstrar exclusão até essa decisão e validação.
4. **Privacidade e retenção de comprovantes — P1 antes de uso público.** Não foi localizada uma política acessível nas rotas/telas ativas examinadas. A exclusão da conta não aciona limpeza de arquivos externos; solicitações de serviço podem preservar evidências e referências pessoais anuladas. Definir retenção, descarte e tratamento de backups/arquivos externos e refletir isso na interface e no procedimento operacional. Não significa que todo arquivo deva ser apagado imediatamente; falta uma regra explícita e sua execução verificável. Na apresentação, usar dados sintéticos.
5. **Karma de administrador — decisão de escopo.** Publicar preço como administrador já dispensa GPS e atribui zero Karma. A rota de votos concede Karma ao autor sem verificar esse papel. Confirmar se “admin sem Karma” deve abranger também avaliações recebidas; se sim, aplicar a regra centralmente e testar. Não foi alterada essa regra nesta auditoria.

### Robustez e manutenção — P2, fora do caminho crítico da apresentação

6. **Confirmação de envio após resposta perdida.** Há proteção de interface e cooldown, mas não foi identificada idempotência durável que devolva o resultado original de um cadastro já confirmado no servidor. O estado incerto precisa ser testado agora; melhorar reconciliação/idempotência pode ser uma entrega posterior, sem prometer garantia de envio único em toda condição de rede.
7. **Paginação da participação.** Notificações e histórico de Karma têm limites de consulta sem navegação por cursor equivalente à central de serviços. Validar comportamento com volume maior, especialmente avisos antigos ainda não lidos; implementar paginação quando esse uso fizer parte do escopo.
8. **Recuperação de desastre.** `back_end/services/transferencia_banco.py` cobre quatro tabelas e recusa schemas diferentes. Não serve como transferência completa do schema atual expandido. Antes de migrar/recriar banco, definir backup completo e ensaiar restauração em ambiente isolado. Não houve perda observada nem execução desse fluxo nesta auditoria.
9. **Reprodutibilidade e ANP opcional.** Documentar/instalar dependências opcionais quando importar planilhas ANP; tratar os três avisos de `openpyxl` da CI e avaliar fixação das dependências ainda abertas, sem confundir isso com falha dos fluxos já compilados.

## O que precisa testar, sem indicação atual para reescrever

- **Mapa:** carga de tiles no celular e na web e atribuição visível. Há relato histórico de HTTP 403; não foi reproduzido nesta auditoria. O servidor de tiles é uma dependência diferente da fonte Overpass/OSM do catálogo. Corrigir fornecedor/configuração apenas se o problema for observado e identificado.
- **Autenticação:** acesso, restauração de sessão, expiração, logout, duas contas e recuperação de senha. A ausência das variáveis do remetente no `.env` local não prova ausência delas no Render.
- **Preços e participação:** cadastro único/lote, indisponibilidade de produto, preço e data/autoria, oferta, voto repetido/trocado, proibição de voto próprio, atualização e estado incerto. A validação de disponibilidade e o tratamento de HTTP 408 já existem; não reaplicar correções antigas.
- **Papéis e GPS:** usuário comum no raio normal e fora dele, permissão negada e admin sem GPS/sem Karma por publicação. O raio laboratorial de 50 km não comprova presença física.
- **IA e mídia:** voz está integrada ao fluxo ativo, inclusive com gravação nativa; não concluir que está ausente a partir dos arquivos legados de voz. Testar permissão, cancelamento, transcrição, foto conhecida, revisão manual, consentimento para comprovante e falha de armazenamento. Leitura da foto e envio de preço permanecem ações separadas.
- **Serviços:** solicitação/revisão administrativa, paginação existente, disponibilidade manual prevalecendo sobre OSM e proteção das fotos privadas, inclusive ao trocar de conta.
- **ANP:** referência identificada como estimativa, período civil, amostra e atualização dos dados efetivamente disponíveis. Não apresentar energia elétrica com preço fabricado.
- **Central de alertas:** favorito e combustível, preferências, queda de preço, processamento, leitura e isolamento entre contas. Flags de execução estão habilitadas; um diagnóstico aprovado não demonstra fila consumida e aviso entregue.
- **Interface:** detalhes expandidos/recolhidos, temas, fonte grande, contraste, foco, leitor de tela, teclado e rolagem. Exportação web demonstra compilação, não aparência ou acessibilidade.

## OSM: estado e pendência operacional

O OSM já teve aplicação real concluída, com backup e conferência de leitura: [execução 46792714160](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46792714160), com fonte de 88 elementos e cinco atualizações de data, sem criação de postos/preços. A compatibilidade dos manifestos arquivados também foi validada sem escrita: [execução 46795461982](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46795461982).

Continua faltando a evidência de uma execução acionada pelo **agendamento real** e a verificação do tratamento de falha/ausência de execução. A tentativa de antecipar o cron não produziu essa evidência; o cron normal foi restaurado. Configuração observada: segunda-feira, 09:17 UTC / 06:17 Fortaleza; próximo horário nominal após esta auditoria: 07/12/2026. O GitHub pode atrasar o disparo; horário nominal não é garantia.

Não reaplicar catálogo, aumentar timeouts ou modificar cron para “corrigir” uma falha não observada. Usar o guia existente `docs/GUIA_OSM_USO_E_MANUTENCAO.md`, manter backup, limites e proteção para novas falhas. Esta revisão não executou automações de escrita nem alterou variáveis do GitHub.

## Fora do aceite desta entrega

Publicação em lojas, abertura para público geral, push nativo, cálculo de custo de combustível no trajeto e recursos opcionais de modo imersivo/emergência precisam de decisão de escopo própria. A rota ativa atualmente abre navegação externa; não foi encontrado cálculo do custo da viagem nesse fluxo. A central interna de notificações existe e deve ser testada; push nativo é outra integração.

## Critério para encerrar a apresentação

Versão identificada e recuperável, acesso no celular/web, checklist crítico aprovado com evidência, ausência de falha que interrompa o roteiro e limitações restantes registradas. Os testes físicos pendentes não podem ser convertidos em “aprovados” a partir dos totais automatizados. Se um recurso opcional falhar, registrar o problema e retirá-lo do roteiro até a correção, sem anunciar homologação completa.

Nesta entrega foram produzidos somente relatório, checklist e evidências de auditoria. O diff de produto anterior foi preservado; nenhum código funcional foi corrigido, nenhuma configuração foi publicada e nenhum dado de negócio foi alterado.
