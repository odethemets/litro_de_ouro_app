# Datas e UTC — Bloco 5

Novas sessões do conector usam `+00:00`. Novos preços usam `UTC_TIMESTAMP()`
explicitamente, assim como eventos, Karma, notificações, ofertas manuais e
solicitações. Isso não reescreve DATETIME já armazenado. A configuração explícita
de uma sessão antiga com `-03:00` continua aceita pelo conector, mas não é padrão.

## Mapa temporal

| Campo/família | Natureza | Proveniência e apresentação |
| --- | --- | --- |
| `registos_preco.data_registro` | Instante de registro | Coluna mista: legados sem origem comprovada permanecem ambíguos; novos INSERTs usam UTC. |
| `eventos_preco.criado_em`, `processado_em` | Instantes | Criados explicitamente com UTC_TIMESTAMP; âncora comprovada da operação de preço, sem inferir o fuso do campo legado. |
| `historico_karma.criado_em` | Instante do evento | Escrita e saldo inicial da migração 004 usam UTC_TIMESTAMP. Serialização explícita UTC. |
| `notificacoes.criado_em`, `lida_em` | Instantes | Escrita UTC_TIMESTAMP. `criado_em` é ISO com Z; leitura mantém contrato booleano `lida`. |
| Favoritos e datas manuais de ofertas | Instantes | Fluxos atuais usam UTC_TIMESTAMP; não se conclui origem de importações históricas arbitrárias. |
| Solicitações, revisão e evidências de serviços | Instantes | Fluxos usam UTC; serialização comum evita acrescentar Z depois de outro offset. |
| OTP, bloqueios e expirações de autenticação | Instantes | Código Python usa UTC ingênuo (`utcnow`) e compara no mesmo domínio. Nenhuma regra de segurança foi alterada. |
| Data da coleta ANP | Data civil | Mantém AAAA-MM-DD, sem deslocamento de dia ou offset. |
| Início/fim de período ANP | Período civil | Mantém datas da referência; não é convertido em instante. |
| Data-base OSM e captura | Instantes com origem da fonte | Preservam os offsets/UTC comprovados na captura e seus hashes. |
| Relatórios novos | Instantes | `datetime.now(timezone.utc)` com offset explícito; não usar o fuso da máquina para decidir origem de dados antigos. |

## Fronteira do banco e serialização

PyMySQL/DATETIME não guarda offset. `services/datas.py::para_banco_utc` converte
um datetime consciente para UTC e remove o tzinfo antes de enviá-lo ao driver;
recusa entrada ingênua, em vez de inferir seu fuso. O teste usa o conversor real
de PyMySQL, sem conexão a banco. Os INSERTs de preço usam o relógio UTC do banco
diretamente, portanto não enviam datetime consciente ao driver.

`serializar_data` acrescenta Z a datetime ingênuo somente com `origem_utc=True`
e evidência do fluxo de escrita. Datetime consciente é normalizado para UTC;
date civil mantém apenas a data; valores ausentes/inválidos tornam-se nulos.

No catálogo, quando existe o evento UTC do mesmo registro, `atualizado_em` usa
esse instante de publicação. Isso não atribui UTC à coluna antiga de preço.
Sem evento, mantém o valor original sem offset. A seleção de último preço
continua seguindo o contrato do Bloco 3, `data_registro DESC, id DESC`.

Nos históricos/Feed/atividade, `data_formatada` continua string. Com evento UTC,
é formatada em Fortaleza, inclusive na passagem de dia. Sem evidência, preserva
o relógio legado e acrescenta “fuso não informado”. São adicionados:

- `data_instante`: instante UTC do evento, ou null;
- `data_original`: campo armazenado preservado, sem offset inventado.

No frontend, `services/datas.ts` separa instante explícito, data civil e relógio
ambíguo. Só instantes explícitos são convertidos para America/Fortaleza.
Catálogo, notificações e Karma usam essa política. Datas sem origem não recebem
mais `-03:00` automaticamente e não entram na comparação visual de frescor de
72 horas. O preço e a disponibilidade continuam visíveis; cor de comparação
não é evidência de verificação do preço.

## Limitações históricas

Não houve migração, conversão em massa ou heurística para identificar fuso.
Registros sem evento/origem continuam ambíguos. O fallback de cooldown para
preço sem evento também não ganha proveniência inventada; sua avaliação
histórica depende da origem registrada. O evento UTC é usado no cooldown
quando existe, preservando as contribuições com âncora conhecida.

A ordem de dados historicamente mistos não é corrigida por reorganização ou
alteração de datas: uma reconciliação histórica exige evidência e autorização
próprias. Workers antigos ainda escrevendo horários locais devem ser considerados
na revisão de uma futura publicação; este trabalho não fez deploy.

## Evidências desta etapa

- 7 testes Python de fronteira/serialização/rotas e passagem de dia aprovados.
- 6 testes frontend temporais aprovados, inclusive comparação entre processos
  com TZ Asia/Tokyo e America/Los_Angeles.
- Regressão de catálogo preserva regras de comparação para instantes explícitos
  e acrescenta caso para legado ambíguo; não enfraquece os testes de preço.
- Tipos TypeScript e Pyright dos arquivos temporais aprovados.
- Blocos 3 e 4 foram reexercitados em fixtures locais (16 cenários SQL e 14 de
  disponibilidade). Nenhuma escrita ou processamento em produção foi realizado.

As contagens finais das suítes completas e testes de navegador constam do
relatório consolidado dos blocos 5 a 8; não representam teste em aparelho físico.
