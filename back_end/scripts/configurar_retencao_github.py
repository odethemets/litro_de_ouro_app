"""Configura somente o workflow do projeto; secrets cifrados com a chave pública GitHub."""
import argparse
import base64
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote,urlunsplit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import requests
from dotenv import dotenv_values
from services.database import config_from_mapping
from services.cliente_dropbox import configuracao,criar_cliente

REPO='odethemets/litro_de_ouro_app'


def url_banco(cfg):
    autoridade='{}:{}@{}:{}'.format(quote(cfg.user,safe=''),quote(cfg.password,safe=''),cfg.host,cfg.port)
    return urlunsplit(('mysql',autoridade,'/'+quote(cfg.database,safe=''),'',''))


def sessao_git():
    env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GCM_INTERACTIVE':'never'}
    proc=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\npath='+REPO+'.git\n\n',
        text=True,capture_output=True,env=env,check=False)
    cred=dict(linha.split('=',1) for linha in proc.stdout.splitlines() if '=' in linha)
    if proc.returncode or not cred.get('password'): raise ValueError('Autenticação Git existente indisponível.')
    s=requests.Session();s.headers.update({'Authorization':'Bearer '+cred['password'],
        'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    return s


def conferir(resposta,codigos):
    if resposta.status_code not in codigos: raise RuntimeError('GitHubHTTP'+str(resposta.status_code))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--env-file',type=Path,required=True)
    p.add_argument('--dropbox-env-file',type=Path,default=ROOT/'.env');p.add_argument('--somente-banco',action='store_true')
    p.add_argument('--aplicar',action='store_true');p.add_argument('--relatorio',type=Path,required=True)
    args=p.parse_args(argv)
    if args.relatorio.exists():p.error('Use relatório novo.')
    rel={'status':'iniciado','aplicar':args.aplicar};sessao=None
    try:
        cfg=config_from_mapping({k:v for k,v in dotenv_values(args.env_file,interpolate=False).items() if v is not None})
        if cfg.database!='litro_de_ouro':raise ValueError('Destino recusado.')
        valores={'RETENCAO_DATABASE_URL':url_banco(cfg)}
        if cfg.ca_file:valores['RETENCAO_DB_CA_PEM']=Path(cfg.ca_file).read_text(encoding='utf-8')
        if not args.somente_banco:
            auth={k:v or '' for k,v in dotenv_values(args.dropbox_env_file,interpolate=False).items() if k.startswith('DROPBOX_')}
            configuracao(auth)
            with criar_cliente(auth,max_retries_on_error=0,max_retries_on_rate_limit=0) as cliente:
                # Valida autorização sem baixar imagens ou criar links.
                from dropbox.exceptions import ApiError
                from services.retencao import ausente
                try:cliente.files_list_folder('/litro_de_ouro_servicos',limit=1)
                except ApiError as erro:
                    if not ausente(erro):raise
            valores.update({'RETENCAO_'+k:v for k,v in auth.items() if v and k in ('DROPBOX_TOKEN','DROPBOX_REFRESH_TOKEN','DROPBOX_APP_KEY','DROPBOX_APP_SECRET')})
        rel['nomes_secrets']=sorted(valores);rel['variavel']='RETENCAO_BANCO_ESPERADO'
        if args.aplicar:
            sessao=sessao_git();url='https://api.github.com/repos/'+REPO+'/actions'
            r=sessao.get(url+'/secrets/public-key',timeout=(8,20));conferir(r,{200});chave=r.json()
            nacl=import_module('nacl.public')
            public_key=nacl.PublicKey(base64.b64decode(chave['key']))
            for nome,valor in valores.items():
                cifrado=base64.b64encode(nacl.SealedBox(public_key).encrypt(valor.encode())).decode()
                r=sessao.put(url+'/secrets/'+nome,json={'encrypted_value':cifrado,'key_id':chave['key_id']},timeout=(8,20));conferir(r,{201,204})
                rel.setdefault('secrets_configurados',[]).append(nome)
            endpoint=url+'/variables/RETENCAO_BANCO_ESPERADO'
            r=sessao.get(endpoint,timeout=(8,20))
            payload={'name':'RETENCAO_BANCO_ESPERADO','value':cfg.database}
            r=sessao.patch(endpoint,json=payload,timeout=(8,20)) if r.status_code==200 else sessao.post(url+'/variables',json=payload,timeout=(8,20))
            conferir(r,{201,204})
            r=sessao.get(endpoint,timeout=(8,20));conferir(r,{200})
            if r.json()['value']!=cfg.database:raise ValueError('Variável não confirmada.')
            rel['status']='configurado'
        else:rel['status']='previa'
    except Exception as erro:
        rel.update(status='falha',erro_tipo=type(erro).__name__)
        if isinstance(erro,RuntimeError) and str(erro).startswith('GitHubHTTP'):rel['codigo']=str(erro)
    finally:
        if sessao:sessao.close()
        args.relatorio.parent.mkdir(parents=True,exist_ok=True)
        with args.relatorio.open('x',encoding='utf-8') as f:json.dump(rel,f,ensure_ascii=False,indent=2)
    print(json.dumps(rel,ensure_ascii=False));return 0 if rel['status']!='falha' else 2


if __name__=='__main__':raise SystemExit(main())
