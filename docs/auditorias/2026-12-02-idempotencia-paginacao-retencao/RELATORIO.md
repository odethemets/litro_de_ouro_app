# Idempotência, paginação e retenção — entrega

Referência: 02/12/2026, America/Fortaleza. Continuação autorizada pelo usuário,
incluindo commit e push para main após os testes. Base local
`3dc3c42c68941e4a8eed97433449d4521d3cf4c4`; main remota conferida antes do push:
`56d2cdafdba3ac8c83ed098bd073a5806dadba13`.

## Resultado

| Bloco solicitado | Implementação entregue |
| --- | --- |
| Idempotência | Migração 007, recibo na mesma transação de preços/Karma/eventos, conflito de conteúdo, consulta autenticada sem GPS, rascunho persistido por conta/API/posto e recuperação após reabertura |
| Paginação | Cursor por ID nas notificações e no histórico de Karma, páginas de 50 (máximo 100), contagem/saldo globais, botões para itens anteriores e descarte de respostas antigas após atualização/troca de sessão |
| Retenção | Política configurável e visível em Configurações, expiração de acesso privado, prévia/limpeza limitada, fila durável de retomada (008), revisão exata do arquivo, proteção de pendências e das cópias recentes, workflow manual sem cron novo |
| Compatibilidade de implantação | Flag de idempotência desligado por padrão; saúde aceita ausência das duas novas tabelas enquanto opcionais, mas continua recusando hash/estado divergente ou migração desconhecida |

Incluídas as correções locais já verificadas na etapa anterior: estorno dos
efeitos de votos na exclusão da conta, regra de Karma administrativo, build com
perfil HTTPS validado e mapa web com Leaflet local. Alterações existentes e
commits locais foram preservados. Arquivos de ambiente privados, exports de
auditoria e relatórios brutos não foram adicionados indiscriminadamente.

## Testes

| Checagem local isolada | Resultado |
| --- | --- |
| Backend, runner oficial | 57 arquivos aprovados: **805 casos unittest** em 55 suítes e 2 scripts de assertivas |
| Frontend completo | **316 testes aprovados**, zero falhas ou skips |
| Pyright | **0 erros, 0 avisos**, 164 arquivos |
| TypeScript | Aprovado, exit 0 |
| ESLint completo, max-warnings=0 | Aprovado, exit 0 |
| Export padrão de produção | `npm run vercel-build` aprovado, perfil HTTPS; saída `front_end/dist` |

Evidências: `backend-resultados.json`, `frontend.log`, `pyright.json`,
`typescript.log`, `lint.log`, `build.log`. Saídas vazias de tipos/lint correspondem
a execução aprovada, não a teste dispensado. O runner offline precisou executar
fora da sandbox Windows porque os testes de relatório e backup usam hardlink;
todos os destinos foram temporários e sintéticos. Nenhum teste foi removido para
contornar a restrição. Ajustados os testes históricos que presumiam a migração
006 como última e os adaptadores de interface para os novos imports.

Cobertura nova: commit confirmado com resposta perdida; repetição sem novos
preços/Karma/eventos; rollback se falha o recibo; conflito de conteúdo; consulta
restrita à conta; reabertura do rascunho; 404 preservando a chave; ausência de
reenvio automático; recusa definitiva; 220 itens paginados sem omissões;
inserção durante paginação; troca de conta/atualização com resposta tardia;
limpeza retomada após exclusão externa e falha no banco; foto pendente, data
desconhecida ou versão alterada preservadas; desvinculação da foto preservando
preços; retenção de backups com verificação de hash e destino; migrações
parciais e metadados divergentes recusados; preflight CORS com chave de envio.

## O que falta para publicar as funções em produção

O código pode ser implantado mantendo a função nova desligada. Para ativá-la:

1. Ensaiar as migrações 007/008, restauração e concorrência em MySQL/TiDB isolado;
   aplicar e conferir no destino revisado. Não houve acesso a banco real aqui.
2. Habilitar `IDEMPOTENCIA_PRECOS_ATIVA=true` no backend após a 007 e conferir
   saúde, capacidade e recuperação de recibo com a versão implantada.
3. Conferir/configurar secrets `RETENCAO_DATABASE_URL`, `RETENCAO_DROPBOX_TOKEN`,
   CA quando necessária e variable `RETENCAO_BANCO_ESPERADO`. Alinhar os prazos
   da API e do executor; revisar a prévia antes da aplicação manual. Não foi
   executada limpeza real, nem criado/agendado job de exclusão automática.
4. Confirmar Render/Vercel no SHA enviado, API HTTPS/CORS e fluxos com os
   provedores: login/e-mail, foto, voz, GPS, Dropbox/Gemini e dispositivos reais.
   SQLite/mocks e export local não equivalem a esse aceite.
5. Conferir política de lixeira/versões do Dropbox, backups gerenciados e
   restauração completa. A rotina implementada não apaga histórico Git ou
   cópias externas ao escopo autorizado. O disparo futuro dos crons existentes
   continua uma verificação operacional; eles não foram alterados.

Comandos, limites, variáveis e sequência completa no
[guia operacional](../../OPERACAO_IDEMPOTENCIA_PAGINACAO_RETENCAO.md).
Não foram solicitadas senhas ou alteradas configurações do Render/TiDB.
Testes de DDL/concorrência real ainda não executados: o Docker local não tinha
daemon disponível. Isso fica como pendência explícita, sem afirmar aplicativo
“100% homologado”. O SHA efetivamente enviado e a verificação remota são
informados na entrega; o próprio arquivo não tenta incluir seu hash futuro.
