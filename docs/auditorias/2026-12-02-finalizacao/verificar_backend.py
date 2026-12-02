"""Executa suítes offline isoladas; evidências apenas nesta pasta de auditoria."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SAIDA = Path(__file__).resolve().parent
BACKEND = SAIDA.parents[2] / 'back_end'
ambiente = dict(os.environ, PYTHONPATH=str(BACKEND), GEOFENCE_RAIO_M='500')
resultados = []
for arquivo in sorted((BACKEND / 'tests').glob('test_*.py')):
    script = arquivo.name in ('test_ia.py', 'test_geofence.py')
    comando = [sys.executable, '-B', str(arquivo)] if script else [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', arquivo.name, '-v']
    proc = subprocess.run(comando, cwd=BACKEND, env=ambiente, capture_output=True, text=True, errors='replace', timeout=180)
    log = proc.stdout + proc.stderr
    (SAIDA / (arquivo.stem + '.log')).write_text(log, encoding='utf-8')
    match = re.search(r'Ran (\d+) tests?', log)
    item = dict(suite=arquivo.name, codigo=proc.returncode, casos=int(match[1]) if match else None, tipo='script_assertivas' if script else 'unittest')
    resultados.append(item)
    print(json.dumps(item), flush=True)
(SAIDA / 'backend-resultados.json').write_text(json.dumps(resultados, indent=2), encoding='utf-8')
raise SystemExit(int(any(r['codigo'] or (r['tipo']=='unittest' and not r['casos']) for r in resultados)))
