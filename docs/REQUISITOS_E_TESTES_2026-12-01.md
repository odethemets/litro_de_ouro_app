# Litro de Ouro — requisitos, usos e rastreabilidade

Validação de 01/12/2026; apresentação informada em 09/12/2026. Complementa o
[relatório dos blocos 5 a 8](VALIDACAO_BLOCOS_5_A_8_2026-12-01.md). Não é declaração
de conformidade integral com norma nem aceite acadêmico.

## Identificadores e estados

Não foi localizado catálogo formal RF/RNF/RN/CU/CT nos Markdown versionados
pesquisados. Usam-se nomes nas tabelas; não foram inventados códigos ou renumerados
os de um documento não recebido. Quando disponível, associar IDs originais às
linhas correspondentes. Implementado refere-se ao código local; automatizado,
ao teste executado; observado, ao navegador local. Confirmação anterior do usuário
sobre notificações não é novo teste de produção. Na conferência final, o código
e os testes já constavam na main em `ca2c2fa8bd6f67484dabf70d3e24c91fa7ad1205`,
por publicação externa à execução do agente. Esta matriz e o relatório consolidado
continuam locais. Versionado na main não significa deploy ou teste em produção.

## Requisitos funcionais

| Nome — ID original não fornecido | Comportamento e aceitação | Evidência/estado |
| --- | --- | --- |
| Catálogo/filtros | Filtrar região/produto/marca antes do limite; ordenar preço/distância; mesma regra de último preço | Implementado/automatizado; catálogo fictício observado |
| Individual/lote/foto | Validar lote inteiro, disponibilidade e preço; revisar vários produtos reconhecidos antes de confirmar | Implementado/automatizado; ensaio físico autenticado pendente |
| Administrador | Autorização no backend; publicar sem GPS e sem gerar Karma | Admin/lote aprovados em simulação; produção não testada |
| Disponibilidade | Manual prevalece sobre OSM; validação sob lock antes de escrever | Implementado; 14 cenários específicos aprovados |
| Conta/sessão | Login isolado por conta; feedback para senha errada; 401 real rejeita sessão correspondente | Automatizado; tela login observada sem submissão |
| Notificações/favoritos | Acesso autenticado; marcar como lida mantendo token válido | Automatizado; confirmação anterior de notificações preservada |
| Karma/votos/atividade | Pontuação/histórico por autorização/origem, sem crédito administrativo | Automatizado; homologação real pendente |
| ANP | Estimativa rotulada por fonte/período civil/amostra; sem inventar preço elétrico | Suítes ANP/médias/auditorias aprovadas; sem nova carga |
| Serviços | Solicitação/revisão autorizadas, evidência isolada por conta, sem caminho arbitrário | Suítes serviços/fotos aprovadas; integração externa pendente |
| Voz/busca | Revisar resultado; cancelamento e tardio não publicam na conta errada | Simulações aprovadas; microfone físico pendente |
| OSM | Captura/validação separadas de comparação/aplicação; falha não remove catálogo | Python implementado/testado; workflow e fonte real pendentes |
| Datas | Offset só com origem comprovada; civil intacta; legado ambíguo explícito | Testes aprovados; UTC→Fortaleza observado na fixture |

## Requisitos não funcionais

| Nome | Critério verificável | Evidência e limite |
| --- | --- | --- |
| Segurança | TLS/hostname e destino esperado; Overpass com allowlist | Conector/transporte testados; provedores não reconfigurados |
| Privacidade | Logs/configuração sem valores privados; segredo fora de EXPO_PUBLIC_ | Diagnósticos e erro de upload testados; não é auditoria integral |
| Resiliência | Tentativas/esperas/tamanho limitados; fonte anterior preservada; sem retry cego de escrita | OSM/lote simulados aprovados; rede pública pendente |
| Consistência | Filtros/ordem no SQL antes do limite; validar antes do INSERT | SQLite/mocks aprovados; TiDB anterior distinto desta etapa |
| Rastreabilidade | Fonte com data-base/hash/manifesto e distinção entre local/publicado | Simulações aprovadas; nenhuma fonte real nova |
| Portabilidade temporal | America/Fortaleza independente do fuso da máquina; civil preservada | UTC/offset/virada/TZ diferentes aprovados; legado sem prova ambíguo |
| Interface web responsiva | Navegador desktop/celular; zoom/links internos controlados | 1280×800 e 390×844 observados; tiles 403 e aparelhos pendentes |
| Qualidade técnica | Testes/tipos/lint/export com resultados reais | 742 Python + 2 scripts, 299 frontend; Pyright geral com 95 erros |

## Regras de negócio

| Regra — ID original não fornecido | Aplicação e limite |
| --- | --- |
| Manual prevalece | COALESCE(disponivel_manual, disponivel_osm) na leitura e na validação de escrita |
| Administrador | Backend decide privilégio; sem GPS/Karma, com preço/oferta validados |
| Lote íntegro | Validar todos os itens antes do INSERT, mantendo locks |
| Duplicidade | Bloqueio simultâneo frontend/cooldown servidor; sem chave durável de idempotência. Perda de confirmação exige conferir antes de repetir |
| Último preço | data_registro DESC, id DESC; histórico misto não reconciliado por suposição |
| ANP/recarga | Média municipal não é preço verificado de cada posto; estação/oferta não autoriza inventar preço; recarga em kWh |
| Proveniência temporal | UTC só com prova do fluxo/fonte; legado sem prova preservado |
| OSM | Falha ou resposta vazia incompatível não vira fonte válida nem autorização de banco |
| Operação explícita | Captura/prévia/aplicação e diagnóstico/rodada/agenda são responsabilidades distintas |
| Sessão | Cancelar/logout/troca de conta descarta respostas tardias da sessão anterior |

## Casos de uso

| Uso — ID original não fornecido | Ator/pré-condição | Fluxo e alternativas |
| --- | --- | --- |
| Consultar catálogo | Visitante/usuário, catálogo disponível | Filtrar Feed/Mapa; mostrar referência/data/origem; sem GPS, sem distância pessoal |
| Registrar lote/foto | Sessão válida/ofertas confirmadas/GPS quando exigido | Selecionar ou ler foto, revisar e confirmar uma vez; falha/409 com mensagem; timeout pode ser incerto |
| Registrar como admin | Autorização do servidor | Publicar sem GPS/Karma; conta comum não herda privilégio |
| Alterar e-mail | Sessão válida/senha atual | Fluxo de confirmação existente; senha errada 403 com mensagem; 401 real mantém rejeição |
| Ler aviso | Sessão válida/aviso existente | Marcar com autenticação; não gerar evento duplicado para teste |
| Solicitar/revisar serviço | Autor/administrador conforme rota | Evidência sob política vigente; erro não revela detalhes ou caminho arbitrário |
| Buscar por voz/texto | Sessão válida quando exigida | Capturar/digitar, revisar; cancelar/logout/troca de conta descarta tardio |
| Capturar OSM | Operador/saída nova/endpoint aprovado | Capturar-validar-arquivar com hash; erro preserva fonte anterior e banco |
| Diagnosticar fila | Operador/configuração correta | Somente leitura/banco esperado; variáveis ausentes por nome; rodada em modo próprio |

## Plano de testes e matriz de rastreabilidade

Critério: exit 0 e asserts de comportamento/contrato, sem escrita real.
Python foi isolado por arquivo porque testes legados substituem módulos globais;
não presumir equivalência com todas as suítes no mesmo processo. Lista/contagens
estão em `back_end/relatorios/blocos5-8-20261201/resultado-final.json`.

| Requisito/uso/regra | Casos e resultados esperados | Evidência executada | Além da automação |
| --- | --- | --- | --- |
| Catálogo/último preço | Empates/limite/filtros coerentes; indisponível não retorna preço | test_consulta_catalogo_sql, test_catalogo_postos, test_medias_iniciais; catalogo/medias frontend | Fixture local; produção não retestada |
| Preços/admin/disponibilidade | Item inválido bloqueia lote antes de escrever; admin sem GPS/Karma | test_precos_lote, test_precos_admin, test_disponibilidade_precos; precos-admin/lote/cadastro frontend | Homologação física pendente |
| Foto/lote | Revisão de vários produtos, uma chamada e bloqueio de toque duplo | leitura-totem/leitor-totem-sessao/precos-lote frontend; test_leitura_totem, test_ia | Câmera/reconhecimento externos pendentes |
| Conta/sessão | Senha errada com feedback, token isolado e tardio após logout descartado | test_auth_regressoes; conta/fundacao/assistente-sessao frontend | Login visual sem envio; E2E pendente |
| Avisos/Karma | Autorização, UTC e pontuação preservados | test_votos_karma, test_executor_alertas; notificacoes/participacao frontend | Confirmação anterior não repetida em produção |
| Datas | 01:30Z cai no dia anterior; offsets equivalentes; civil/legado preservados | test_datas (7), datas.test.cjs (6), catálogo | 12Z→09h observado localmente |
| OSM | Sucesso/429/503/timeout/esgotamento/inválido preservam regras/fonte | robusta (11), local (13), batch (20), operação (21), revisão (11), bbox (2) e demais OSM | Fonte pública/runner não validados |
| Entradas/configuração | Sem execução na importação; argv/exit; nomes sem segredo; diagnóstico sem rodada | entradas (6), CLI (9), configuração (5), agendados (7), executor (17) | Nenhuma migração/rodada real |
| ANP/importadores/auditoria | Fonte/período/limites/destino/prévia consistentes | preparacao_anp, previa_importacao_anp, importadores_seed e auditorias | Sem aplicar dados |
| Serviços/fotos | Isolar conta/evidência; permissões/caminhos/retorno opcional | solicitacoes_servico/servicos, reconciliacao, fotos_servicos, dropbox_totem (3) | Provedor não usado |
| Mapa/links | +/− não encaminha URL interna como externa | mapa-links/navegacao-externa/busca-no-mapa frontend | Clique e Feed/Mapa observados; tiles 403 |
| Voz/cancelamento | Tardio/erro/logout/troca não publica em sessão errada | voz-busca/voz-revisao/assistente-sessao; transcricao/correcao backend | Microfone físico pendente |

## Defeitos conhecidos e encerramento

- Pyright geral: 95 erros em nove arquivos de testes/auxiliares; recorte alterado
  sem erro. Sem supressão e sem alegar aprovação geral.
- Export compila, mas configuração HTTP local impede runtime HTTPS de produção.
  Configuração correta e teste do export pendentes.
- Tiles 403 no localhost: verificar configuração/política/provedor; não confundir
  com Overpass nem inferir bloqueio mundial.
- Nova fonte municipal e integração Python/workflows pendentes; duplicação inline existe.
- Histórico sem origem e falta de idempotência durável são limites explícitos.
- Sem teste físico/produção nesta etapa; checklist curto no relatório principal.
- IDs formais exigem associação ao documento original, sem renumerá-los.

Encerramento local não equivale à aprovação integral: os arquivos finais de
documentação ainda precisam de publicação; configuração, implantação e testes
pendentes não são comprovados pelo SHA do código. Instruções operacionais,
GitHub e hospedagem estão no relatório principal e nos guias de datas/entradas/OSM.
