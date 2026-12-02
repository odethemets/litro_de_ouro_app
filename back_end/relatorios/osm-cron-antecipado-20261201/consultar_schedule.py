"""Observa runs públicos do cron; não dispara jobs nem acessa banco/credenciais."""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

URL = 'https://api.github.com/repos/odethemets/litro_de_ouro_app/actions/workflows/osm_operacao.yml/runs?branch=main&event=schedule&per_page=5'
with urlopen(Request(URL, headers={'User-Agent': 'LitroDeOuro-Codex', 'Cache-Control': 'no-cache'}), timeout=20) as resposta:
    dados = json.load(resposta)
novos = [{k: r[k] for k in ('id', 'event', 'head_sha', 'status', 'conclusion', 'created_at', 'html_url')}
         for r in dados['workflow_runs'] if r['created_at'] >= '2026-12-02T02:35:00Z']
resultado = {'consultado_em_utc': datetime.now(timezone.utc).isoformat(), 'novas_execucoes_schedule': novos}
pasta = Path(__file__).resolve().parent
(pasta / 'ultimo-status.json').write_text(json.dumps(resultado, indent=2), encoding='utf-8')
with (pasta / 'observacoes.jsonl').open('a', encoding='utf-8') as arquivo:
    arquivo.write(json.dumps(resultado) + '\n')
print(json.dumps(resultado))
