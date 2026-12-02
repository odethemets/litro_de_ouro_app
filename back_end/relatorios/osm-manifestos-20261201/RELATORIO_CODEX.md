# Compatibilidade da fonte OSM arquivada — 01/12/2026

## Resultado

Correção integrada ao main remoto, SHA `58d00684fef35ea1f777b0d4be42b9147be05697`, após teste da mesma revisão em branch. [Execução GitHub46795461982](https://github.com/odethemets/litro_de_ouro_app/actions/runs/46795461982) aprovada com **aplicar=false**, sem captura nova e **sem escrita no TiDB**. Usou o caminho opcional real de fonte arquivada: origem, download, bytes/validade, prévia e revisão humana. Etapas de aplicação e backup anterior à escrita foram skipped, como esperado.

## Correção

`back_end/scripts/validar_fonte_arquivada_osm.py` aceita os dois contratos conhecidos:

- Atual: mapa arquivos, sem exigir um status que esse produtor não publica.
- Legado: status=ok e mapa sha256, conservando a exigência anterior.
- Se ambos os mapas existirem, ambos precisam concordar com o hash real da fonte. Mapa incorreto não é ignorado por haver outro correto. Status presente precisa ser ok; chaves JSON repetidas em manifesto/relatório agora são recusadas.

Sem alteração nas verificações de artefato não expirado, tamanho, nome/ID, run/tentativa, sucesso da origem, branch main do mesmo repositório, hash do commit/bytes, município, coordenadas, idade até30dias e tolerância de futuro5min. Relatório da captura precisa continuar statusok, com o mesmo hash e mysql_consultado=false/gravacao_banco_habilitada=false. As regras de aplicação, backup, limites e histórico não foram modificadas. Nenhum manifesto ou byte do artefato real foi reescrito.

`back_end/tests/test_fonte_arquivada_osm.py`: mantidos os21 casos existentes e acrescentados4 testes (com subcenários) para ambos os formatos, conflito/incompletude/falha, duplicidade de chaves e produtor real→consumidor real com somente HTTP simulado. Corrige a lacuna de testar apenas manifesto sintético legado.

Os dois arquivos não existiam na cópia Windows, atrasada em relação ao main remoto. Foram trazidos da revisão83b9b50 e alterados pontualmente, sem reset/pull sobre o trabalho anterior. Publicação em codex/osm-manifestos-20261201 e integração fast-forward com SHA esperado83b9b50; nenhum workflow, secret, variável ou cron alterado. Guia local docs/GUIA_OSM_USO_E_MANUTENCAO.md atualizado para registrar a correção e o procedimento de fonte arquivada.

## Validação local

Venv existente, sem instalar pacotes:

```powershell
# Dentro de back_end
.\venv\Scripts\python.exe -B -m unittest discover -s tests -p test_fonte_arquivada_osm.py -v
.\venv\Scripts\pyright.exe scripts/validar_fonte_arquivada_osm.py tests/test_fonte_arquivada_osm.py
# Também executado na raiz
back_end\venv\Scripts\python.exe -B -m unittest discover -s back_end/tests -p test_captura_osm_local.py -v
```

25 testes de fonte arquivada aprovados em0,770s;20 do capturador aprovados em0,564s. Pyright dirigido: zero erros/avisos. Totais locais45, sem somar subtestes ou execuções repetidas. Logs testes-fonte-arquivada.log/testes-capturador.log.

Além dos testes, o arquivo real de captura anteriormente recusado foi validado diretamente sem rede/banco e sem editar seu manifesto. Evidência: fonte-real-conferida.json. Esse ensaio não substitui a verificação de origem pela API, exercitada no GitHub.

## Teste real no GitHub e proveniência

Run46795461982, branch codex/osm-manifestos-20261201, SHA58d0068; mesma revisão integrada ao main após sucesso. Inputs em disparo.json:

| Input | Valor |
| --- | --- |
| aplicar | false |
| fonte_run_id |46792714160|
| fonte_artefato_id |15562925891|
| fonte_sha256 |96e9542da330ac59c1374a09b7ee59b5d97dd6c17755f619ee55a794e0bf75e5|

Origem comprovada: tentativa1 do run46792714160, concluído com sucesso no main do mesmo repositório, commit83b9b50. Artefato osm-fonte-46792714160-1 não expirado. A permissão de prévia em branch não altera a exigência de que a captura de origem venha do main; a escrita continua exigindo main/primeira tentativa.

O job de captura nova foi skipped. O job operar executou **84 testes aprovados** (25 fonte arquivada,22 sincronização,21 operação,5 revisão,11 isolamento/configuração) e depois validou origem/bytes reais. O SHA256 extraído do artefato operacional permanece idêntico ao da captura original. Data-base preservada:2026-12-02T02:07:35Z;88 elementos. Não se apresentou o arquivo como captura nova.

Prévia TiDB: statusok,0 novos,55 existentes,9 ambíguos,24 ignorados, **0 metadados planejados/0 aplicados**,0 inseridos/0 vinculados. Fonte já aplicada anteriormente, por isso não restaram propostas. Etapas Arquivar backup antes da escrita, Aplicar uma unica vez e Conferir repeticao sem gravar foram skipped por aplicar=false. A preparação ainda gera seu snapshot local de estado para o relatório; isso não é escrita no banco.

Artefato oficial final: osm-operacao-46795461982-1, ID15562918388. JSON/CSV inspecionados e extraídos em artefato/; resumo em resultado-github.json contém origem e conferência do hash. ZIP não foi entregue. Não houve alteração de credenciais/agenda/guardas nem nova liberação de falhas históricas. A correção cobre compatibilidade e não elimina a possibilidade de indisponibilidade de servidores externos em futuras capturas.

## Diffs e próximo passo

validador.diff delimita a mudança do script contra83b9b50. [Comparação completa publicada](https://github.com/odethemets/litro_de_ouro_app/compare/83b9b50ec3d78e5d6c219eaea6e8dbd40d493ee1...58d00684fef35ea1f777b0d4be42b9147be05697) inclui script e testes. Sem mudança no capturador ou workflow nesta etapa.

O caminho de recuperação manual por fonte arquivada está validado. Próximos itens de manutenção: monitoramento/notificações e ausência de execução, detecção de variação anormal, ensaio de restauração e observação do primeiro cron real. Nenhuma aplicação adicional é necessária para concluir esta correção.
