# OSM — guia de uso e manutenção do Litro de Ouro

Referência: 01/12/2026, fuso America/Fortaleza. Repositório: odethemets/litro_de_ouro_app. Banco esperado: litro_de_ouro. Este guia descreve o fluxo GitHub atual; a cópia Windows pode estar atrás do main remoto. O relatório da execução fica em back_end/relatorios/osm-aplicacao-github-20261201/.

## 1. Onde operar

Abra [Actions → OSM - operacao controlada](https://github.com/odethemets/litro_de_ouro_app/actions/workflows/osm_operacao.yml). Use esse fluxo para a operação completa. Não ative simultaneamente automações antigas de importação ou outro cron para a mesma finalidade.

O caminho normal é:

1. Capturar uma fonte municipal nova, com HTTPS e limites de tempo/tamanho.
2. Conferir município, geometria, data, estrutura e hash; arquivar os mesmos bytes.
3. Baixar o artefato validado e comparar com o catálogo TiDB.
4. Gerar plano, backup reduzido do estado e lista para revisão humana.
5. Quando habilitado, arquivar o backup no GitHub **antes** de escrever.
6. Reconstruir estado e plano sob transação/locks; recusar divergência.
7. Aplicar as mudanças seguras e confirmar os valores antes do commit.
8. Repetir a comparação em leitura; exigir zero novos e zero metadados pendentes.

OSM informa cadastro, marca e disponibilidade explícita. Este fluxo não cadastra preços observados, Karma ou eventos de preço. Dados manuais prevalecem. Ausência de tag não significa ausência de combustível. Ambiguidades não são fundidas automaticamente.

## 2. Fazer uma prévia manual

1. Na página Actions, clique em **Run workflow**.
2. Escolha **main** e deixe **aplicar desmarcado**.
3. Deixe fonte_run_id, fonte_artefato_id e fonte_sha256 vazios para fazer uma captura nova.
4. Inicie uma única execução e espere os jobs fonte e operar terminarem.
5. Na página da execução, abra os passos de captura e preparação e baixe os artefatos, se precisar conferir detalhes.
6. Confira status, SHA do commit/fonte, data-base, banco, contagens de novos/existentes/ambíguos/ignorados e plano_metadados.

Um job verde de captura não comprova acesso ao TiDB. Um teste com aplicar=false não comprova escrita. As datas dos relatórios são UTC: subtraia três horas para comparar com Fortaleza. A data-base da fonte é a data dos dados OSM, não o horário do commit no banco.

## 3. Aplicar manualmente

Use **uma nova execução**, main, primeira tentativa, com **aplicar marcado**, depois de revisar a operação. O caminho normal captura novamente: o plano pode mudar em relação a uma prévia anterior, mas os limites, backup, revisão de falhas e comparação do plano reconstruído continuam obrigatórios dentro dessa nova execução.

Durante a execução, confirme nesta ordem:

- Preparar previa e backup: sucesso.
- Arquivar backup antes da escrita: sucesso, com ID do artefato.
- Aplicar uma unica vez: sucesso.
- Conferir repeticao sem gravar: sucesso, zero pendências.
- Guardar relatorios e revisao: sucesso.

Não use **Re-run jobs** para reaplicar: a escrita exige run_attempt=1. Um run vermelho depois de começar a aplicação não significa necessariamente rollback; consulte os relatórios antes de qualquer repetição.

## 4. Funcionamento agendado

Agenda existente: segunda-feira, 09:17 UTC / **06:17 de Fortaleza**. O GitHub pode atrasar o despacho; não é uma garantia de início no segundo exato. A execução ocorre no main remoto, independentemente de o computador Windows estar ligado.

Para testar o cron antes da segunda-feira, registre o cron original e a revisão do workflow, programe um horário próximo no main e acompanhe um run cujo evento seja **schedule**. Não substitua essa evidência por workflow_dispatch. Prefira restringir o teste a dia/mês/horário em vez de repeti-lo a cada poucos minutos; o cron não tem campo de ano, então é obrigatório removê-lo depois do teste. Assim que o run agendado for criado, restaure `17 9 * * 1`, preservando outras mudanças concorrentes, e acompanhe o run até o fim. Se o GitHub não disparar dentro da janela de observação definida, restaure mesmo assim e registre o teste como não comprovado. Não deixe uma agenda temporária aberta indefinidamente.

Teste realizado na noite de01/12 para02/12/2026: alvo23:42Fortaleza, observado por aproximadamente30min após o alvo, sem novo evento schedule. Cron normal restaurado e conteúdo original conferido byte a byte, commit56d2cda. Esse teste não homologou o agendador; as execuções manuais aprovadas comprovam o fluxo OSM, não a pontualidade do cron. Evidências em back_end/relatorios/osm-cron-antecipado-20261201/RELATORIO_CODEX.md.

Variáveis em **Settings → Secrets and variables → Actions → Variables**:

| Variável | Função / estado conferido |
| --- | --- |
| OSM_OPERACAO_AGENDADA | true habilita o fluxo completo no cron |
| OSM_ESCRITA_AGENDADA | true permite aplicar no cron; false deixa somente preparação/prévia |
| OSM_BANCO_ESPERADO | litro_de_ouro; divergência impede operação |
| OSM_MAX_NOVOS | 20 na conferência atual; limite por execução |
| OSM_MAX_METADADOS | 1000 na conferência atual; limite por execução |
| OSM_FALHA_REVISADA_RUN_ID | ID da última falha efetivamente investigada; não é botão genérico de desbloqueio |
| OSM_PREVIA_AGENDADA / OSM_PREVIA_COM_BANCO | false na conferência atual; pertencem ao fluxo separado de prévia |

Não aumente limites só para fazer um run passar. Se a mudança esperada é pequena, o responsável pode definir limites menores após revisão. Novos postos e alterações de metadados têm limites independentes.

Secrets existentes: OSM_DB_HOST/PORT/USER/PASSWORD/NAME para leitura e OSM_WRITE_DB_HOST/PORT/USER/PASSWORD/NAME para escrita; CA PEM opcional nos nomes OSM_DB_CA_PEM/OSM_WRITE_DB_CA_PEM. Ausência de CA própria não desliga TLS: o driver verifica pelas raízes do sistema. Nunca coloque valores desses secrets em logs, relatórios ou mensagens.

## 5. O que conferir depois de cada execução

- Jobs e passos finais verdes, especialmente aplicação e conferência.
- Hash da fonte consistente entre captura, preparação e aplicação.
- Fonte recente, município correto e volume de elementos plausível. A referência atual de 88 elementos não é contagem fixa nem prova de cobertura completa.
- Novos/inseridos/vinculados e metadados aplicados correspondentes ao plano.
- Zero pendências na conferência posterior.
- Casos ambíguos/ignorados disponíveis em revisao.csv/revisao.json, sem decisões preenchidas automaticamente.
- Artefato de backup presente antes da escrita, e relatório final arquivado.

Os relatórios/fonte ficam normalmente por30 dias; o artefato específico de backup fica por90 dias conforme o workflow. O backup é um snapshot reduzido do catálogo/ofertas consultados, não backup completo do TiDB nem substituto de um plano de recuperação do banco.

## 6. Se falhar

| Sinal | Ação |
| --- | --- |
| 502/503/504, timeout ou DNS | Conferir endpoint, tentativa e ambiente. A contingência é limitada; não aumentar timeout indiscriminadamente nem disparar vários runs paralelos. |
| 403/406/429, Retry-After ou TLS | Respeitar a recusa/espera e investigar política/certificados. Não usar insecure, desabilitar TLS ou contornar bloqueios. |
| Fonte inválida, antiga, futura, município/hash divergente | Recusar a fonte; capturar outra válida. Não alterar a data ou o hash para obter aprovação. |
| Credencial/CA/banco esperado divergente | Conferir somente os nomes/configuração no ambiente adequado; não publicar valores ou trocar permissões automaticamente. |
| Migração pendente/divergente | Encaminhar revisão do schema; não executar DDL para esconder erro de importação. |
| Plano/estado mudou após backup | Interromper e gerar preparação nova. Não forçar o plano anterior sobre dados mais recentes. |
| Backup ausente/expirado, upload falhou | Não liberar escrita. Conferir artefato, hash e prazo; o backup de preparação deve ter até2 horas. |
| commit_incerto ou falha depois de aplicar | Não repetir escrita. Preservar run/fonte/hash/backup; consultar o estado em leitura e reconciliar o resultado com o plano. |
| Conferência final com pendências | Investigar divergência antes de uma nova escrita. Não ignorar o erro para deixar o workflow verde. |

### Revisar uma falha anterior

Identifique o run exato e a etapa que falhou. Se operar foi pulado e só houve falha na captura, não houve aplicação desse run. Se a aplicação começou, verifique o banco e o possível commit antes de concluir.

Somente depois da investigação e autorização do responsável, atualize OSM_FALHA_REVISADA_RUN_ID para o ID realmente revisado. Abra uma **nova execução**, em vez de reexecutar o run antigo. Uma falha posterior volta a bloquear a escrita, como previsto. Não desative essa proteção para resolver indisponibilidade do Overpass.

## 7. Fonte arquivada: recuperação manual controlada

O main também possui os inputs opcionais fonte_run_id, fonte_artefato_id e fonte_sha256. Eles devem ser preenchidos juntos e preservam a data original, exigindo origem main do mesmo repositório, tentativa de origem bem-sucedida, artefato não expirado, hash e conteúdo validados. Não há reaproveitamento automático nem transformação de fonte antiga em captura nova.

**Compatibilidade corrigida em58d0068:** o validador aceita o manifesto atual com mapa arquivos e o legado com status=ok/mapa sha256. Se os dois mapas estiverem presentes, ambos devem apontar para o mesmo hash. Status de falha, chaves repetidas, hashes divergentes e metadados incompletos são recusados. Origem main, repositório, tentativa, município, validade temporal e ausência de escrita no relatório de captura continuam obrigatórios. Não edite manifestos/bytes de artefatos para contornar a recusa.

A [validação real sem escrita](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46795461982) reutilizou fonte_run_id=46792714160, fonte_artefato_id=15562925891 e fonte_sha256=96e9542da330ac59c1374a09b7ee59b5d97dd6c17755f619ee55a794e0bf75e5. A data-base permaneceu2026-12-02T02:07:35Z. Estes valores documentam o ensaio; não são configuração permanente nem devem ser usados depois de expiração/idade máxima. Para outra fonte, obtenha os três campos da mesma captura bem-sucedida, rode primeiro aplicar=false e confira origem_fonte.json/relatório antes de decidir sobre aplicação.

## 8. Manutenção preventiva

| Frequência/evento | Procedimento |
| --- | --- |
| Cada cron | Responsável confere falha/sucesso, idade da fonte, backup e conferência final. |
| Falha de workflow | Receber notificação do GitHub e investigar; definir também quem acompanha ausência de execução/último sucesso antigo. Notificação de falha não detecta sozinha que o cron não rodou. |
| Mensalmente ou após falhas de endpoint | Conferir instâncias globais e política do Overpass, URLs permitidas e limites. Testar mudança em branch e no runner antes de integrar. |
| Alteração de script/workflow/dependência | Rodar testes isolados, checagem de tipos e uma captura/prévia real; depois escrita controlada com backup/conferência quando autorizada. |
| Periodicamente, com ambiente descartável | Ensaiar restauração de backup completo e reconciliação do snapshot OSM; registrar tempo de recuperação. Esse ensaio ainda precisa ser demonstrado. |
| Mudança de schema/credenciais | Revisar migrações, TLS, destino e privilégio mínimo; primeiro testar somente leitura. |
| Novos/ambíguos/ignorados | Revisar individualmente nomes, proximidade e duplicatas node/way, com evidência. Não fundir por suposição. |

Testes locais de captura, dentro de C:\litro_de_ouro\back_end, usando venv existente:

```powershell
.\venv\Scripts\python.exe -B -m unittest discover -s tests -p test_captura_overpass.py
.\venv\Scripts\python.exe -B -m unittest discover -s tests -p test_captura_osm_robusta.py
.\venv\Scripts\python.exe -B -m unittest discover -s tests -p test_captura_osm_local.py
.\venv\Scripts\python.exe -B -m unittest discover -s tests -p test_osm_batch.py
.\venv\Scripts\pyright.exe scripts/capturar_osm_local.py tests/test_captura_osm_local.py tests/test_captura_overpass.py
```

Testes da operação: test_osm_online.py, test_operacao_osm.py, test_preparar_revisao_osm.py e test_prever_osm_github.py; a versão remota nova inclui test_fonte_arquivada_osm.py. Execute cada suíte em processo próprio. Não use teste de escrita na base real para validar uma refatoração. A cópia Windows precisa conter os arquivos da revisão testada; não fazer reset/pull forçado sobre alterações locais.

## 9. O que ainda precisa evoluir

1. Manter o teste integrado produtor→consumidor ao alterar capturador/manifestos; a compatibilidade atual foi corrigida e validada sem escrita.
2. Definir responsável/alertas de falha e de falta de atualização; testar a entrega dos alertas.
3. Implantar uma checagem de diferenças anormais na fonte (queda brusca de elementos, mudanças inesperadas), além dos limites absolutos de escrita já existentes.
4. Demonstrar restauração e guardar backups pelo prazo operacional definido, fora da expiração dos artefatos quando necessário.
5. Observar o primeiro cron real após a integração. Um dispatch manual aprovado não é evidência de que o horário agendado já ocorreu.
6. Se a disponibilidade exigida superar a de servidores públicos, avaliar extrato regional ou provedor/instância dedicada, com custo, atualização, parser e proveniência revisados. Não mudar o tipo de fonte silenciosamente.

Não existe promessa técnica de zero falhas em serviços públicos externos. O objetivo é diminuir indisponibilidade, detectar rapidamente e impedir que uma falha de rede ou uma fonte ruim danifique o catálogo. Tiles/imagens do mapa são outro serviço: captura Overpass verde não homologa a renderização do mapa.

Referências: [instâncias e políticas Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances), [notificações de workflows GitHub](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs). Os servidores públicos podem ficar sobrecarregados; a documentação OSM aponta alternativas como instância própria/provedor e extratos regionais. A contratação ou instalação de alternativas não foi realizada.
