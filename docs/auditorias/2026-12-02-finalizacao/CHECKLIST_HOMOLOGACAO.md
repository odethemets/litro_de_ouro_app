# Checklist — apresentação no celular e na web

Referência: 02/12/2026. Estado inicial: pendente de execução manual. Testes automatizados aprovados não marcam estas caixas.

Registrar por execução: versão/commit, URL, aparelho/SO, navegador, conta de teste, data, resultado e evidência. Usar ambiente e dados de homologação; operações com banco/provedores reais não foram realizadas na auditoria.

## 0. Preparação para o Render — antes dos testes de 03/12/2026

Pontos conferidos no código em 02/12/2026. Configuração efetivamente aplicada no Render/Vercel ainda precisa ser confirmada; nenhuma destas caixas significa configuração online já validada.

- [ ] **Disponibilidade antes do login:** aquecer `/health/live` e `/health/ready` na API escolhida e aguardar ambas responderem 200 antes de abrir/restaurar a sessão. `front_end/src/services/API.ts` usa 15 s; `front_end/src/contexts/AuthContext.tsx` usa 10 s em `/auth/perfil`. Se houver partida após hibernação, esse tempo pode ser insuficiente. Distinguir timeout/rede de credencial inválida; não aumentar os limites como correção presumida. Registrar o aquecimento e testar partida a frio separadamente, se fizer parte do aceite. Saúde 200 não comprova login ou provedores.
- [ ] **Origem web e bundle:** confirmar `APP_ENV=production` e `CORS_ORIGINS` com a origem HTTPS exata do frontend, incluindo porta não padrão quando houver, sem caminhos, credenciais ou `*`. Origens múltiplas são separadas por vírgula. Conferir a origem de preview/túnel efetivamente usada. Confirmar `EXPO_PUBLIC_API_URL` no ambiente do build; mudar a variável exige reconstruir e publicar o bundle antes de validar o navegador. O script existente é `npm run vercel-build`, executado em `front_end`; a configuração Vercel também executa `node scripts/check-vercel-env.cjs` antes dele. CORS é uma verificação do navegador, distinta da conectividade do aplicativo nativo.
- [ ] **Geofence real:** confirmar `GEOFENCE_RAIO_M=500` no processo ativo do Render antes do teste de usuário comum. `back_end/app/utils/geofence.py` tem padrão 500 m; 50000 m é configuração laboratorial e invalida a homologação do limite normal. Registrar a configuração aplicada e testar dentro/fora do raio com GPS real; não deduzir o valor remoto pelo `.env` local.
- [ ] **Provedores:** conferir a configuração no Render sem copiar valores secretos para relatórios: `GOOGLE_SCRIPT_URL` e `GOOGLE_SCRIPT_SECRET` para e-mail; `GEMINI_API_KEY` e modelo/permissões disponíveis para voz e leitura do totem; `DROPBOX_TOKEN` e permissões de armazenamento para comprovantes e fotos privadas. Os módulos Dropbox são `back_end/services/dropbox_services.py` e `back_end/services/fotos_servicos.py`. Depois de conferir a presença, validar os fluxos com dados de homologação: presença de variável não comprova validade da chave, quota ou disponibilidade do provedor.
- [ ] **Banco e versão implantada:** identificar o banco conectado ao Render e separar contas/postos de homologação antes de publicar preços, votar ou processar alertas, pois essas operações persistem dados. Não executar exclusão de conta. Registrar os commits efetivamente implantados no Render e Vercel e compará-los com o código escolhido. O merge local `3dc3c42` incorpora a `main` remota `56d2cda`; o código funcional e workflows conferidos coincidem com o remoto. Portanto, um deploy no commit remoto correspondente pode ser equivalente sem conter o SHA do merge local. Ainda é necessário comprovar o commit implantado; não assumir deploy ou enviar os relatórios/backups locais apenas para igualar SHAs.

## 1. Preparação e acesso — P0

- [x] Conciliar versão local/remota preservando o trabalho local: merge `3dc3c42`, conferido em 02/12/2026. Ver `docs/conciliacao/2026-12-02/RELATORIO_CODEX.md`. A implantação online continua pendente de conferência na seção 0.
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

Etapa posterior: idempotência durável, paginação e retenção implementadas, com
ensaios offline. Ver [relatório e condições de publicação](../2026-12-02-idempotencia-paginacao-retencao/RELATORIO.md).
Migrações e integração real continuam sujeitas à homologação; os testes locais
não preenchem automaticamente as caixas externas deste checklist.

Atualização técnica posterior em 02/12/2026: exclusão/votos e Karma administrativo
corrigidos e testados em SQLite isolado; build HTTPS e mapa web corrigidos e
observados localmente. Ver [evidências das correções](../2026-12-02-correcoes-221002/RELATORIO_CORRECOES.md).
O usuário escolheu ambiente local isolado. Isso não marca como executadas as
caixas de aparelho físico, provedores, Render/Vercel ou TiDB real acima.

| Cenário | Ambiente / versão | Resultado | Evidência / problema | Responsável / próxima ação |
| --- | --- | --- | --- | --- |
| A preencher após executar | — | Pendente | — | — |

Aceite da apresentação: itens P0 aprovados e cada recurso P1 incluído no roteiro aprovado; limitações e itens excluídos explicitados. Exclusão de conta não deve integrar a demonstração antes da decisão e validação dos efeitos dos votos.
