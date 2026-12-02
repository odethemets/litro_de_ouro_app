# Integração e teste real da automação OSM — 01/12/2026

## Resultado

Correção publicada no main remoto, SHA `6b2b0647be7833ceacb3026fa47c01eff39cbea2`. Fluxo completo de captura, publicação/download de artefato, conferência de hash, prévia TiDB e revisão humana aprovado no GitHub Actions com `aplicar=false`. Nenhuma escrita de teste no TiDB. Após autorização explícita posterior do responsável, a revisão da falha anterior foi registrada: OSM_FALHA_REVISADA_RUN_ID=46760242104, confirmada por leitura após HTTP204. Esse bloqueio histórico da escrita agendada foi removido, preservando as proteções.

- [Execução completa aprovada](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46791244632).
- [Captura isolada aprovada na branch](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46791041772).
- [Diferenças publicadas contra o main anterior](https://github.com/odethemets/litro_de_ouro_app/compare/28764657757f6ed3034fd51a72d46e56542bfd79...6b2b0647be7833ceacb3026fa47c01eff39cbea2).

Datas dos artefatos em UTC (02/12) correspondem à noite de 01/12 em Fortaleza. Não foi aguardado um evento cron real futuro.

## Alterações

1. `.github/workflows/osm_fonte.yml`: usa o capturador local validado e `--contingencia`, preservando outputs sha256_fonte/artefato_fonte, nomes/caminhos dos artefatos, retenção e concorrência. Base foi o workflow remoto atualizado, preservando actions fixadas por SHA; a cópia local estava seis commits atrás.
2. `back_end/scripts/capturar_osm_local.py`: servidor VK e consulta por ID/recorte validados anteriormente; publica em GITHUB_OUTPUT somente o hash dos bytes válidos arquivados. Contingência opcional de até três endpoints HTTPS permitidos (VK/private.coffee/principal), apenas em falhas transitórias, pausa de 10s e limites individuais existentes (120s HTTP; processo150s). Não repete 403/406/429/TLS/Retry-After ou corpo inválido. Registra tentativas sem cabeçalhos privados e apaga corpos/cabeçalhos temporários.
3. `back_end/tests/test_captura_osm_local.py`: 20 testes finais, incluindo outputs, hash, limites, erro/contingência e bloqueios de TLS/recusa/Retry-After.
4. `back_end/tests/test_captura_overpass.py`: testes antigos extraíam AST de funções inline que já não existiam no workflow remoto. Foram substituídos por três testes do contrato workflow→CLI e dos outputs/artefatos/permissões. Testes de transporte/recuperação continuam na suíte robusta (11); validação da fonte está nos 20 testes do CLI. A cópia anterior do teste foi preservada nesta pasta.

Nenhum cron, secret, credencial, permissão administrativa ou flag de ativação/escrita foi alterado. A API do GitHub foi utilizada com o conector para publicação e, para dispatch não disponível no conector, com autenticação já configurada no Git Credential Manager, sem imprimir/persistir tokens. O navegador foi apenas inspecionado, não autenticado ou usado para alterações.

## Testes e evidências

- Local, venv existente: 3 contrato +11 robusta +20 CLI +20 batch = **54 testes aprovados**, em processos separados; logs nesta pasta. Não somar execuções anteriores/repetidas. Pyright dirigido aos três Python alterados: zero erros/avisos, tipos.log.
- Primeiro teste remoto `46790540669`, SHA3a2484b: código passou, captura VK recebeu504 em42,78s. Não contou como homologação; motivou contingência limitada. Falha registrada sem acesso ao banco.
- Captura isolada final `46791041772`: 54 testes e captura aprovados, 88 elementos; HTTP200 em17,84s, TLS verificado. capturou na primeira tentativa VK; fallback real não foi necessário nesta execução.
- Operação completa `46791244632`, main6b2b064: job fonte aprovado, 54 testes, 88 elementos; VK200 em32,30s. Job operar aprovado: **59 testes** (22 online,21 operação,5 revisão,11 isolamento da configuração), download do artefato, validação de hash e consulta TiDB somente leitura. Escrita e conferência após escrita foram explicitamente puladas por aplicar=false.
- `previa-runner.json`, extraído do artefato oficial de operação: statusok; **0 novos,55 existentes,9 ambíguos,24 ignorados;5 metadados planejados,0 aplicados**. A fonte baixada no job de operação tem exatamente o hash publicado pelo job fonte.
- Hash desta nova fonte do runner: `ae744b279ee65d0b8ab7322b5a55aaa18197507dfb9eeb375eade3a415bb8fdf`; data-base2026-12-02T01:56:28Z. Não é o hash da captura Windows nem foi apresentada fonte anterior como nova. As cinco propostas renovam novamente a data OSM, pois a fonte do runner é mais recente; nenhum preço foi criado.
- Artefatos no run completo: `osm-fonte-46791244632-1` (15562445326) e `osm-operacao-46791244632-1` (15561017597). A revisão mantém os9 ambíguos/24 ignorados sem decisões automáticas. Download inspecionado em memória, sem distribuir ZIP.

## Agenda e único bloqueio operacional pendente

Configuração observada, não alterada: OSM_OPERACAO_AGENDADA=true e OSM_ESCRITA_AGENDADA=true; cron segunda09:17UTC =06:17Fortaleza (próxima prevista:07/12/2026, sujeita ao despacho do GitHub). Fluxo de prévia separado permanece desativado: OSM_PREVIA_AGENDADA=false e OSM_PREVIA_COM_BANCO=false. Não ativar dois fluxos concorrentes só para testar.

A proteção verificar_historico exige que a falha mais recente esteja revisada. Antes da autorização: OSM_FALHA_REVISADA_RUN_ID=`44412625396`; falha mais recente de osm_operacao.yml=`46760242104`. Conferidos os jobs e logs: falhou na captura (502/timeout), e operar foi skipped. Essa execução não chegou ao banco, portanto não há commit incerto dela a reconciliar.

Foi tentado registrar essa revisão pela API, mas **a revisão automática de aprovação rejeitou a alteração antes da execução**: a variável pode liberar futuras escritas agendadas no TiDB, e integração/teste não foi considerada autorização explícita para essa liberação. Nenhum PATCH foi realizado; não se contornou a rejeição. Mantida a proteção e concluído todo o trabalho de integração/teste não dependente dela.

Após o pedido de autorização, o responsável autorizou explicitamente a atualização para46760242104 e a liberação das futuras atualizações agendadas, mantendo backup, limites e proteção para novas falhas. Executado PATCH somente dessa variável, HTTP204, e GET confirmou46760242104. OSM_OPERACAO_AGENDADA e OSM_ESCRITA_AGENDADA seguem true; limites observados OSM_MAX_NOVOS=20 e OSM_MAX_METADADOS=1000. Evidência em revisao-falha-autorizada.json. Nenhuma escrita no TiDB ou execução extra de workflow foi feita nesta liberação. Novas falhas continuam exigindo revisão; o próximo cron real ainda não foi observado, e o teste em aplicar=false não comprova uma escrita agendada futura.

## Estado local

Preservado o trabalho anterior e os relatórios Windows/TiDB. Publicação feita a partir do main remoto atual2876465 em branch codex/osm-captura-vk-20261201 e integração fast-forward com SHA esperado; nenhum reset, stash ou rebase da cópia local. A branch main local permanece no HEAD anterior, com os quatro arquivos alterados correspondendo à correção publicada; não se fez pull sobre o diretório de trabalho. O status local usa a referência origin/main anterior, sem novo fetch.

Testes novos foram adicionados ao arquivo de testes existente, que ficou com552 linhas; possível divisão futura por contrato/transporte. O capturador tem325 linhas. Não houve refatoração adicional nesta entrega.
