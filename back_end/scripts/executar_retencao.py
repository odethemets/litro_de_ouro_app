"""Prévia por padrão; aplicação explícita, limitada e sem remover pastas."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services import retencao
from services.database import config_from_mapping, get_db_connection
from services.cliente_dropbox import criar_cliente, disponivel


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--imagens',action='store_true')
    parser.add_argument('--backups-dir',type=Path)
    parser.add_argument('--aplicar',action='store_true')
    parser.add_argument('--banco')
    parser.add_argument('--limite',type=int,default=25,choices=range(1,101))
    parser.add_argument('--saida',type=Path,required=True)
    args=parser.parse_args(argv)
    if not args.imagens and args.backups_dir is None: parser.error('Selecione imagens e/ou pasta de backups.')
    if args.aplicar and args.imagens and not args.banco: parser.error('Aplicação de imagens exige --banco.')
    if args.saida.exists(): parser.error('Use um relatório novo; não sobrescreva a prévia anterior.')
    conn=None; cliente=None
    rel={'status':'iniciado','aplicar':args.aplicar,'criado_em_utc':datetime.now(timezone.utc).isoformat(),
         'candidatos':0,'removidos':0,'erros':[]}
    try:
        politica=retencao.politica_env(os.environ)
        if args.imagens:
            if not disponivel(os.environ): raise ValueError('Autenticação Dropbox ausente ou incompleta')
            cfg=config_from_mapping(os.environ)
            conn=get_db_connection(config=cfg,read_only=not args.aplicar)
            with conn.cursor() as cursor:
                cursor.execute('SELECT DATABASE() AS banco')
                destino=cursor.fetchone()
                if not destino or destino['banco'] != (args.banco or cfg.database):
                    raise ValueError('Banco diferente do destino esperado.')
            cliente=criar_cliente(timeout=15,max_retries_on_error=1,max_retries_on_rate_limit=1,
                user_agent='LitroDeOuro-Retencao/1.0')
            itens=retencao.planejar_imagens(conn,cliente,politica,limite=args.limite)
            conn.rollback()
            if args.aplicar:
                anteriores=retencao.pendentes(conn,args.limite)
                itens=list({r['id']:r for r in anteriores+itens}.values())[:args.limite]
            rel['candidatos']+=len(itens)
            rel['imagens']=[{'id':r['id'],'categoria':r['categoria']} for r in itens]
            if args.aplicar:
                for item in itens:
                    try: rel['removidos']+=int(retencao.aplicar_imagem(conn,cliente,item,politica))
                    except Exception as erro:
                        conn.rollback(); rel['erros'].append({'id':item['id'],'tipo':type(erro).__name__})
                rel['recibos_limpeza_removidos']=retencao.limpar_recibos(conn,politica,limite=args.limite)
        if args.backups_dir is not None:
            autorizado=(ROOT/'backups').resolve()
            if not autorizado.is_relative_to(ROOT.resolve()): raise ValueError('Raiz de backups fora do projeto.')
            alvo=args.backups_dir.resolve(strict=True)
            if not alvo.is_relative_to(autorizado): raise ValueError('Pasta fora de back_end/backups.')
            itens=retencao.planejar_backups(alvo,politica,limite=args.limite)
            rel['candidatos']+=len(itens)
            rel['backups']=[{'sha256':r['sha256']} for r in itens]
            if args.aplicar:
                for item in itens:
                    # Recalcula a proteção dos backups recentes antes de cada remoção.
                    atual=retencao.planejar_backups(alvo,politica,limite=100)
                    if not any(r==item for r in atual): raise ValueError('Plano de backups mudou.')
                    retencao.aplicar_backup(alvo,item); rel['removidos']+=1
        rel['status']='falha' if rel['erros'] else 'ok'
    except Exception as erro:
        rel.update(status='falha',erro_tipo=type(erro).__name__)
    finally:
        for recurso in (conn,cliente):
            if recurso is not None:
                try: recurso.close()
                except Exception: rel.update(status='falha',erro_tipo='FalhaAoFecharConexao')
        args.saida.parent.mkdir(parents=True,exist_ok=True)
        with args.saida.open('x',encoding='utf-8') as stream: json.dump(rel,stream,ensure_ascii=False,indent=2)
    print(json.dumps(rel,ensure_ascii=False))
    return 0 if rel['status']=='ok' else 2


if __name__=='__main__': raise SystemExit(main())
