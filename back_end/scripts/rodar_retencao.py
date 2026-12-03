"""Executor manual com CA temporária e diagnóstico sem credenciais."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services.cliente_dropbox import disponivel


def main(env=None,executar=None):
    env=dict(os.environ if env is None else env)
    executar=executar or subprocess.run
    banco=env.get('RETENCAO_BANCO_ESPERADO','').strip()
    modo=env.get('RETENCAO_APLICAR','false').lower()
    if modo not in {'true','false'} or not banco or not env.get('DATABASE_URL','').strip() or not disponivel(env):
        print(json.dumps({'status':'configuracao_incompleta'})); return 2
    raiz=Path(__file__).resolve().parents[1]
    comando=[sys.executable,'-B',str(raiz/'scripts/executar_retencao.py'),'--imagens','--banco',banco,
             '--limite','25','--saida','relatorios/retencao/resultado.json']
    if modo=='true': comando.append('--aplicar')
    try:
        with TemporaryDirectory(prefix='ldo-retencao-') as pasta:
            ca=env.pop('RETENCAO_DB_CA_PEM','')
            if ca.strip():
                arquivo=Path(pasta)/'ca.pem'; arquivo.write_text(ca,encoding='utf-8'); arquivo.chmod(0o600)
                env['DB_SSL_CA']=str(arquivo)
            return executar(comando,cwd=raiz,env=env,check=False).returncode
    except OSError:
        print(json.dumps({'status':'falha_ao_executar'})); return 2


if __name__=='__main__': raise SystemExit(main())
