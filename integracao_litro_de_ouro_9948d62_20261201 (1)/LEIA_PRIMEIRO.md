# Integração do pacote de retomada

Base pública conferida: 9948d6297424857453e0782eb5b4cddc6350c39a. Integração feita em /workspace/litro_de_ouro_integracao_20261201. A cópia antiga /workspace/litro_de_ouro_app foi preservada com seus ajustes locais. Nenhum commit/push/deploy ou acesso ao TiDB foi executado.

Foram integrados 11 arquivos, incluindo dois novos. Usar os arquivos completos em CODIGOS ou a INTEGRACAO.patch contra a base compatível, preservando alterações locais ao integrar. A documentação acadêmica anterior continua válida para o escopo; esta integração acrescenta uma regressão técnica, sem novos RF/CU.

## Correção adicional

Foi reproduzida uma falsa divergência do plano ao reexecutar com coordenadas float retornadas pelo driver. O JSON era relido como Decimal e, na forma canônica, número e texto eram diferentes. A normalização numérica do snapshot agora é consistente. Um teste novo reproduziu a falha antes da correção e passou depois. NaN/infinito continuam recusados.

## Validação atual

- Importadores: 20 testes (19 da preparação anterior + regressão de coordenadas).
- Infraestrutura: 23.
- Complemento OSM: 33.
- Bbox: 2.
- OSM batch: 20.
- Total: 98 testes selecionados; rede bloqueada durante as suítes simuladas. OCR executado diretamente com suas assertivas aprovado.
- Pyright: nove arquivos, zero erros e avisos, usando dependências da venv de teste.
- git diff --check aprovado. Esses resultados não são uma taxa de cobertura global nem teste de banco real/concorrência real.

## Aplicação no computador do responsável

1. Integrar os arquivos de CODIGOS/back_end, conservando backup/ajustes locais. Se usar patch, primeiro git apply --check INTEGRACAO.patch e depois git apply INTEGRACAO.patch. Não usar as duas formas de cópia.
2. Executar TESTAR_BLOCOS.ps1; esperado 98 casos mais OCR.
3. Executar GERAR_PREVIA.ps1 com a conta administrativa correta. Conferir o plano de 12 estações, o destino e o hash.
4. Executar APLICAR_CATALOGO.ps1 com o plano/hash revisado. A aplicação não foi executada pelo agente.
5. Preservar o backup/relatório e conferir o mapeamento dos IDs gerados. Médias de rede não são gravadas como preços observados; os 12 eletropostos podem aparecer sem tarifa individual.

Os legados de seed estão desativados. O cadastro novo preserva ofertas existentes, valida permissão/destino, não impõe IDs do seed e relata commit incerto sem prometer reversão. Consulta OSM duplicada corrigida não comprova conectividade externa municipal.
