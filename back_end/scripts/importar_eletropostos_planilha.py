"""Prévia comparada por identidade física; aplicação transacional com hash e backup."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from services.database import config_from_mapping,get_db_connection
from services.deduplicacao_eletropostos import confrontar,preparar_registro,preparar_identidade
from scripts import importar_catalogo_eletropostos as legado


def capturas(pasta):
    dados=json.loads((pasta/'manifesto.json').read_text(encoding='utf-8'))
    detalhes=pasta/'detalhes-com-horario/manifesto.json'
    extras={str(r['dados']['id']):r for r in json.loads(detalhes.read_text(encoding='utf-8'))['estacoes']} if detalhes.exists() else {}
    validacoes=pasta/'validacoes-externas.json'
    verificacoes=json.loads(validacoes.read_text(encoding='utf-8')) if validacoes.exists() else {}
    complemento=pasta/'complementos.json'
    complementos=json.loads(complemento.read_text(encoding='utf-8')).get('fontes_por_id',{}) if complemento.exists() else {}
    operadores=pasta/'operadores.json'
    fontes_operadores=json.loads(operadores.read_text(encoding='utf-8')).get('fontes_por_id',{}) if operadores.exists() else {}
    adicionais=pasta/'fontes-adicionais.json'
    fontes_adicionais=json.loads(adicionais.read_text(encoding='utf-8')).get('fontes_por_id',{}) if adicionais.exists() else {}
    linhas=[]
    for linha in dados['estacoes']:
        if linha.get('status')=='ok': linha=extras.get(str(linha['dados']['id']),linha)
        if linha.get('status')=='ok' and str(linha['dados']['id']) in verificacoes:
            linha={**linha,'validacao_externa':verificacoes[str(linha['dados']['id'])]}
        if linha.get('status')=='ok' and str(linha['dados']['id']) in complementos:
            linha={**linha,'fonte_complementar':complementos[str(linha['dados']['id'])]}
        if linha.get('status')=='ok' and str(linha['dados']['id']) in fontes_operadores:
            linha={**linha,'fonte_operador':fontes_operadores[str(linha['dados']['id'])]}
        if linha.get('status')=='ok' and str(linha['dados']['id']) in fontes_adicionais:
            linha={**linha,'fonte_adicional':fontes_adicionais[str(linha['dados']['id'])]}
        data=datetime.fromisoformat(linha['consultado_em_utc'])
        if data.tzinfo is None or not datetime.now(timezone.utc)-timedelta(hours=48)<=data<=datetime.now(timezone.utc)+timedelta(minutes=5):
            raise ValueError('Captura expirada: reconsultar a fonte.')
        linhas.append(linha)
    return linhas,dados['planilha_sha256']


def classificar(linhas,catalogo):
    novos=[];decisoes=[];existentes=list(catalogo)
    for linha in linhas:
        base={'linha':linha['linha'],'url':linha['url'],'nome':linha.get('nome_planilha'),
            'html_sha256':linha.get('html_sha256'),'consultado_em_utc':linha['consultado_em_utc']}
        try:
            if linha.get('fonte_operador'):
                from services.fontes_operadores import projetar
                linha=projetar(linha,linha['fonte_operador'])
                base['operador_aplicado']=linha['proveniencia_operador']
            identidade=preparar_identidade(linha)
            matches=confrontar(identidade,existentes)
            if matches:
                estado='duplicado' if all(m['estado']=='duplicado' for m in matches) and len(matches)==1 else 'pendente_identidade'
                decisoes.append({**base,'estado':estado,'correspondencias':matches});continue
            posto=preparar_registro(linha)
        except ValueError as erro:
            decisoes.append({**base,'estado':'incompleto','motivo':str(erro),
                **({'validacao_externa':linha['validacao_externa']} if linha.get('validacao_externa') else {})});continue
        matches=confrontar(posto,existentes)
        if matches:
            estado='duplicado' if all(m['estado']=='duplicado' for m in matches) and len(matches)==1 else 'pendente_identidade'
            decisoes.append({**base,'estado':estado,'correspondencias':matches});continue
        novos.append(posto);existentes.append({**posto,'id':None})
        complemento=posto.get('proveniencia_complementar')
        decisoes.append({**base,'estado':'inserir','mapbox_id':posto['mapbox_id'],
            'tarifa_fonte_nao_cadastrada':linha['dados'].get('priceKwh') if linha['dados'].get('priceKwh') is not None else (complemento or {}).get('campos',{}).get('tarifa'),
            'dados_fonte':linha.get('dados_originais',linha['dados']),
            **({'dados_cadastro_revisados':linha['dados']} if linha.get('proveniencia_operador') else {}),
            **({'complemento_aplicado':complemento} if complemento else {})})
    return novos,decisoes


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capturas',type=Path,required=True);p.add_argument('--env-file',type=Path,required=True)
    p.add_argument('--admin-id',type=int,required=True);p.add_argument('--banco',required=True)
    p.add_argument('--plano',type=Path,required=True);p.add_argument('--aplicar',action='store_true')
    p.add_argument('--sha256');p.add_argument('--backup',type=Path);p.add_argument('--relatorio',type=Path)
    args=p.parse_args(argv);conn=None;commit_tentado=False;confirmado=False
    try:
        if args.aplicar and (not args.sha256 or not args.backup or not args.relatorio): p.error('Aplicação exige SHA da prévia, backup e relatório novos.')
        saidas=[args.backup,args.relatorio] if args.aplicar else [args.plano]
        if any(x.exists() for x in saidas): raise ValueError('Saída já existe.')
        if len({x.resolve() for x in saidas+[args.plano,args.env_file]})!=(4 if args.aplicar else 2): raise ValueError('Entradas e saídas devem ser distintas.')
        cfg=config_from_mapping({k:v for k,v in dotenv_values(args.env_file,interpolate=False).items() if v is not None})
        if cfg.database!=args.banco or args.banco!='litro_de_ouro': raise ValueError('Destino recusado.')
        adm=dotenv_values(ROOT/'.env',interpolate=False).get('ADMIN_USUARIO_IDS','') or ''
        os.environ['ADMIN_USUARIO_IDS']=adm
        if args.admin_id not in legado.administradores(): raise ValueError('Conta administrativa não configurada.')
        linhas,sha_planilha=capturas(args.capturas)
        conn=get_db_connection(config=cfg,read_only=not args.aplicar)
        if args.aplicar: conn.begin()
        with conn.cursor() as c:
            if args.aplicar:
                c.execute('SELECT id FROM usuarios WHERE id=%s FOR UPDATE',(args.admin_id,))
                if not c.fetchone(): raise ValueError('Administrador não encontrado.')
            c.execute('SELECT id,'+','.join(legado.COLUNAS)+' FROM postos ORDER BY id'+(' FOR UPDATE' if args.aplicar else ''))
            catalogo=list(c.fetchall())
        novos,decisoes=classificar(linhas,catalogo)
        fonte_sha=hashlib.sha256(legado.canonico(novos).encode()).hexdigest()
        identidade=hashlib.sha256(legado.canonico([cfg.host,cfg.port,cfg.user,cfg.database]).encode()).hexdigest()
        itens=[]
        for posto in novos:
            normal={k:posto[k] for k in legado.COLUNAS}
            for campo in ('latitude','longitude'): normal[campo]=str(Decimal(str(normal[campo])).quantize(Decimal('.000001')))
            itens.append({'posto':normal,'horario_fonte_original':posto['horario_funcionamento'],'referencia_nao_aplicada':None})
        plano_catalogo=legado.construir_plano(conn,itens,fonte_sha,identidade,args.banco,args.admin_id,args.aplicar)
        plano={'catalogo':plano_catalogo,'catalogo_antes_sha256':hashlib.sha256(legado.canonico(catalogo).encode()).hexdigest(),
            'planilha_sha256':sha_planilha,'decisoes':decisoes}
        contagem={e:sum(d['estado']==e for d in decisoes) for e in ('inserir','duplicado','incompleto','pendente_identidade')}
        if args.aplicar:
            bruto=args.plano.read_bytes()
            if hashlib.sha256(bruto).hexdigest()!=args.sha256: raise ValueError('Hash da prévia diverge.')
            esperado=json.loads(bruto)
            data=datetime.fromisoformat(esperado['gerado_em_utc'])
            if not datetime.now(timezone.utc)-timedelta(hours=24)<=data<=datetime.now(timezone.utc)+timedelta(minutes=5): raise ValueError('Prévia expirada.')
            if legado.canonico(esperado['plano'])!=legado.canonico(plano): raise ValueError('Catálogo ou fonte mudou: gerar nova prévia.')
            legado.salvar(args.backup,{'finalidade':'estado_anterior','plano':plano,'plano_sha256':args.sha256})
            mapeamento=legado.gravar(conn,plano_catalogo);commit_tentado=True;conn.commit();confirmado=True
            legado.salvar(args.relatorio,{'status':'aplicado','contagem':contagem,'mapeamento':mapeamento,
                'precos_inseridos':0,'karma_adicionado':0,'eventos_preco':0,'plano_sha256':args.sha256})
            print(json.dumps({'status':'aplicado','contagem':contagem,'precos_inseridos':0}))
        else:
            conn.rollback()
            sha=legado.salvar(args.plano,{'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'plano':plano})
            print(json.dumps({'status':'previa','contagem':contagem,'plano_sha256':sha}))
        return 0
    except Exception as erro:
        print(json.dumps({'status':'aplicado_relatorio_pendente' if confirmado else 'resultado_incerto' if commit_tentado else 'interrompido',
            'erro_tipo':type(erro).__name__,'motivo':str(erro) if isinstance(erro,ValueError) else 'Detalhes privados omitidos.'},ensure_ascii=False))
        return 2
    finally:
        if conn is not None:
            conn.rollback();conn.close()


if __name__=='__main__':raise SystemExit(main())
