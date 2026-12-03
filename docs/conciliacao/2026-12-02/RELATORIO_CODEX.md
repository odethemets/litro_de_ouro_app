# Conciliação local com o GitHub — 02/12/2026

## Resultado

Concluída somente a preparação da versão solicitada. A `main` local incorpora todos os commits da `origin/main` observada, preserva o commit local e seus arquivos e não apresenta conflitos. Nenhum push, deploy, alteração de cron/variáveis ou operação de banco foi executado.

| Referência | Commit |
| --- | --- |
| Local antes da integração | `58a7263e72e5ea7e3ae780c5d9c922ead8b0b73c` |
| GitHub incorporado | `56d2cdafdba3ac8c83ed098bd073a5806dadba13` |
| Integração local | `3dc3c42c68941e4a8eed97433449d4521d3cf4c4` |

Foi criada a referência de segurança `codex/backup-local-20261202-58a7263`, apontando para o commit local anterior. A integração foi feita por merge normal, sem reescrever o histórico. A `main` ficou dois commits à frente da `origin/main`: o commit local preexistente e o merge. Isso é esperado, pois a integração foi local.

## Preservação e conteúdo incorporado

- Os ajustes OSM locais já coincidiam com os respectivos arquivos remotos; foram preservados sem adaptações.
- Os 177 arquivos adicionados pelo commit local, incluindo relatórios, backups, fontes e guia OSM, continuam com os mesmos blobs Git.
- Os dois commits de origem são ancestrais do merge final.
- Não há diferença entre o código/workflows local e remoto nos diretórios `.github`, `back_end/app`, `back_end/services`, `back_end/scripts`, `back_end/tests`, `front_end/src` e `front_end/tests`.
- Foram incorporados 19 arquivos de atualizações remotas: workflows, runner de testes, correções de tipagem de testes/helpers, pequeno ajuste de tipagem do auditor e documentação/evidências anteriores.
- Nenhum arquivo do frontend foi alterado pela integração. A homologação no celular/web continua fora desta entrega.

## Verificações desta execução

- Runner oficial `back_end/scripts/testar_ci.py`: **51 arquivos aprovados**, correspondendo a **758 casos unittest em 49 suítes e 2 scripts de assertivas**, zero falhas. Testes offline, sem banco ou provedores reais.
- Pyright 1.1.414: **152 arquivos, zero erros e zero avisos** no ambiente local atualizado. Os avisos remotos anteriores sobre dependência opcional não foram reproduzidos neste ambiente.
- Nenhum conflito pendente no índice Git.
- Verificação de whitespace aprovada considerando CRLF (`core.whitespace=cr-at-eol`). A checagem padrão acusa os CRLF de um JSON histórico incorporado do remoto; seu conteúdo não foi reformatado.
- Não foram repetidas as verificações do frontend, pois seu conteúdo não mudou nesta integração.

## Evidências

- `conferencia.json`: ancestralidade, commits e comparação dos arquivos locais preservados.
- `atualizacao.diff`: diferença completa entre o commit local anterior e o merge.
- `resultados.json`, `backend-resultados.json` e `pyright.json`: resultados desta execução.
- Logs individuais dos testes: `back_end/relatorios/ci/`.

O relatório de auditoria anterior permanece como registro histórico da cópia antes da conciliação; a divergência de versão e os 88 erros locais de tipagem ali registrados foram resolvidos pela integração verificada aqui. As outras correções e homologações daquele plano não foram executadas.

O merge está registrado em Git. Este relatório e os novos resultados/logs são arquivos locais adicionais, sem publicação automática.
