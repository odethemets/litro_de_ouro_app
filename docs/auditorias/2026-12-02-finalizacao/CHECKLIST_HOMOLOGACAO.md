# Checklist — apresentação no celular e na web

Referência: 02/12/2026. Estado inicial: pendente de execução manual. Testes automatizados aprovados não marcam estas caixas.

Registrar por execução: versão/commit, URL, aparelho/SO, navegador, conta de teste, data, resultado e evidência. Usar ambiente e dados de homologação; operações com banco/provedores reais não foram realizadas na auditoria.

## 1. Preparação e acesso — P0

- [ ] Conciliar versão local/remota preservando o trabalho local; identificar o commit e eventuais alterações usadas na demonstração.
- [ ] Abrir a versão escolhida no celular e na web; conferir API e endereço acessível pela rede do aparelho.
- [ ] Confirmar contexto HTTPS para os recursos web que dependem de permissões.
- [ ] Disponibilizar duas contas comuns e uma administrativa, sem dados pessoais reais no roteiro.
- [ ] Fazer login, reabrir o app, expirar/renovar a sessão conforme comportamento esperado e sair.
- [ ] Trocar entre as contas e confirmar que favoritos, preferências, comprovantes e votos não se misturam.
- [ ] Testar recuperação/verificação de e-mail se esses fluxos forem apresentados.

## 2. Consulta e cadastro — P0

- [ ] Carregar catálogo e mapa; confirmar tiles, marcadores e atribuição no aparelho e navegador.
- [ ] Buscar por texto, abrir detalhes e navegar para a rota externa.
- [ ] Conferir filtros, ordenação, fonte, data/autoria e ausência de preço quando não houver dado válido.
- [ ] Publicar preço único e lote em posto/produtos compatíveis, conferir resultado após nova consulta.
- [ ] Rejeitar produto indisponível, entrada inválida e duplicidade no lote com mensagem clara.
- [ ] Usuário comum: GPS normal, dentro/fora do raio e permissão negada. Não usar raio de 50 km como comprovação presencial.
- [ ] Administrador: publicar sem GPS e confirmar zero Karma por publicação.
- [ ] Duplo toque, queda de rede, timeout/resposta perdida e retorno ao formulário: nenhum sucesso presumido, comprovante indevido ou repetição automática insegura.
- [ ] Confirmação de oferta: sucesso e falha de rede, seguida de recarga para conferir o estado.
- [ ] Segunda conta vota, repete e troca voto; conferir contagens, score e Karma segundo a regra definida.
- [ ] Impedir voto próprio e conferir novo ID de preço sem avaliações herdadas.

## 3. Recursos com permissões/provedores — P1 quando apresentados

- [ ] Voz: permitir/negar microfone, gravar, cancelar, transcrever e pesquisar; testar no celular e navegador.
- [ ] Foto conhecida: câmera/galeria, leitura, revisão manual e envio separado do preço.
- [ ] Consentimento do comprovante desativado/ativado; testar falha de armazenamento em homologação e mensagem apresentada.
- [ ] Trocar conta/posto durante leitura ou upload, cancelar e confirmar descarte do resultado anterior.
- [ ] Solicitar serviço com foto privada, revisar como administrador e conferir autorização de leitura entre contas.
- [ ] Verificar paginação da central de serviços e disponibilidade manual após revisão.
- [ ] ANP: origem, período civil, amostra e distinção entre estimativa e preço informado; energia sem referência inexistente.
- [ ] Favoritar posto e combustível, configurar alerta, gerar evento em homologação, processar e receber na central.
- [ ] Marcar aviso como lido, recarregar e conferir isolamento entre contas; diferenciar execução de diagnóstico de processamento efetivo.

## 4. Apresentação e acessibilidade — P0

- [ ] Temas claro/escuro e contraste de texto, estados, preços e botões.
- [ ] Fonte ampliada sem cortar ações/preços; rolagem até o fim nas telas principais.
- [ ] Teclado aberto, foco visível, botão voltar, modal, cancelamento e navegação por teclado na web.
- [ ] Leitor de tela com rótulos e ordem compreensível nas ações do roteiro.
- [ ] Detalhes: cartão de referência primeiro/expandido; outros cartões conforme o comportamento definido.
- [ ] Ensaiar o roteiro completo em ambos os ambientes e registrar falhas antes de considerá-lo aprovado.

## 5. Operação — acompanhamento, sem reaplicar dados

- [ ] Conferir execução OSM com evento `schedule`, backup, limites, conclusão e leitura posterior; não confundir execução manual com agendamento validado.
- [ ] Conferir como falha ou ausência de disparo será percebida pelo responsável; preservar a proteção para novas falhas.
- [ ] Confirmar processamento agendado da central de alertas com evidência de fila consumida e aviso visível em homologação.

## Antes de abertura ao público — fora do aceite da apresentação

- [ ] Definir e testar efeitos da exclusão de conta sobre votos, score e Karma de terceiros em banco isolado.
- [ ] Definir privacidade, retenção e limpeza de evidências externas/backups; disponibilizar a informação ao usuário.
- [ ] Decidir se o administrador também deve ficar sem Karma de avaliações recebidas.
- [ ] Ensaiar restauração completa do schema atual antes de usar qualquer procedimento de migração/recuperação.

## Registro de resultados

| Cenário | Ambiente / versão | Resultado | Evidência / problema | Responsável / próxima ação |
| --- | --- | --- | --- | --- |
| A preencher após executar | — | Pendente | — | — |

Aceite da apresentação: itens P0 aprovados e cada recurso P1 incluído no roteiro aprovado; limitações e itens excluídos explicitados. Exclusão de conta não deve integrar a demonstração antes da decisão e validação dos efeitos dos votos.
