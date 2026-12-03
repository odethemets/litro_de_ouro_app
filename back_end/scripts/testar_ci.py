"""Executa somente testes offline, em processos isolados, sem carregar .env."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saida',type=Path,default=ROOT/'relatorios/ci')
    args=parser.parse_args(argv)
    saida = args.saida
    saida.mkdir(parents=True, exist_ok=True)
    resultados = []
    for teste in sorted((ROOT / 'tests').glob('test_*.py')):
        if teste.name in {'test_ia.py', 'test_geofence.py'}:
            comando = [sys.executable, '-B', '-c', f"import runpy; runpy.run_path({str(teste)!r}, run_name='__main__')"]
        else:
            comando = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', teste.name, '-v']
        proc = subprocess.run(comando, cwd=ROOT, capture_output=True, text=True, timeout=180)
        log = proc.stdout + proc.stderr
        (saida / (teste.stem + '.log')).write_text(log, encoding='utf-8')
        contagem = re.search(r'Ran (\d+) tests?', log)
        item = dict(suite=teste.name, codigo=proc.returncode,
                    casos=int(contagem.group(1)) if contagem else None)
        resultados.append(item)
        print(json.dumps(item), flush=True)
        if proc.returncode:
            print(log, flush=True)
    (saida / 'resultado.json').write_text(json.dumps(resultados, indent=2) + '\n', encoding='utf-8')
    return int(any(item['codigo'] != 0 for item in resultados))


if __name__ == '__main__':
    raise SystemExit(main())
