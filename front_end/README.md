# Litro de Ouro — frontend web

Atualização de 02/12/2026: [relatório atual](../docs/auditorias/2026-12-02-idempotencia-paginacao-retencao/RELATORIO.md)
e [guia de ativação de idempotência, paginação e retenção](../docs/OPERACAO_IDEMPOTENCIA_PAGINACAO_RETENCAO.md).

O produto validado é o site acessado pelo navegador, inclusive no celular.
O projeto usa Expo/React Native Web; esta entrega não é teste de aplicativo instalado.

Em `C:\litro_de_ouro\front_end`, com as dependências do lock instaladas:

```powershell
node --test tests/*.test.cjs
npx tsc --noEmit
npm run lint
npm run vercel-build
```

Desenvolvimento local: `npm run web -- --localhost --port 18766`.
EXPO_PUBLIC_API_URL deve apontar para a API pretendida. HTTP só é aceito em
**desenvolvimento**; export de produção exige HTTPS, sem credenciais ou query.
Sucesso do export não comprova configuração válida em runtime. Não colocar
segredos em EXPO_PUBLIC_, que entra no JavaScript público.

O comando de exportação agora carrega o perfil de produção do Expo e valida a
URL **antes** de compilar. `.env.production.local` tem precedência sobre
`.env.local`; nesta máquina foi configurado com a API HTTPS pública já usada pela
CI. Em outra máquina, copie `.env.production.example` para `.env.production.local`
e confira o destino. O perfil de desenvolvimento existente foi preservado.

O mapa web usa o Leaflet instalado no projeto. `prestart`, `preweb` e o export
geram `mapaRuntime.gerado.js/.css` a partir de `mapaHtml.ts`, que continua a fonte
comum do comportamento nativo/web. Não edite os arquivos gerados manualmente;
inclua-os junto ao código quando publicar. Não são baixados scripts de CDN na web
e não é necessário liberar o iframe para acessar a sessão.

Na validação de 01/12/2026, API HTTP local impediu inicialização do export no
navegador. A proteção foi preservada. A inspeção usou desenvolvimento e API
fictícia de loopback, sem editar `.env`:

```powershell
# Terminal separado: sem banco, escritas recusadas.
C:\litro_de_ouro\back_end\venv\Scripts\python.exe C:\litro_de_ouro\back_end\tests\servidor_interface_local.py

# Apenas neste processo de desenvolvimento:
$env:EXPO_PUBLIC_API_URL='http://127.0.0.1:18765'
npm run web -- --localhost --port 18766
```

A API fictícia fornece somente o catálogo de demonstração. Não simula login,
publicação, notificações ou foto/voz. Encerre os processos ao terminar.
Fluxos autenticados têm testes automatizados e continuam pendentes de ensaio
integrado em homologação. Microfone, GPS e Safari reais exigem aparelho físico.

Veja o [relatório atual](../docs/VALIDACAO_BLOCOS_5_A_8_2026-12-01.md), a
[política temporal](../docs/datas_utc.md) e a
[matriz de requisitos e testes](../docs/REQUISITOS_E_TESTES_2026-12-01.md).
