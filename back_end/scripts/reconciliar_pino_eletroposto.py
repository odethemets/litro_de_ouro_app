"""Corrige somente o pino de um cadastro manual identificado por endereço exato."""
import argparse,hashlib,json,os,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from scripts.importar_eletropostos_planilha import capturas
from scripts import importar_catalogo_eletropostos as legado
from services.database import config_from_mapping,get_db_connection
from services.deduplicacao_eletropostos import preparar_identidade,rua_numero,normalizar,distancia
from services.fontes_operadores import projetar


def planejar(atual,captura):
    c=projetar(captura,captura['fonte_operador']);identidade=preparar_identidade(c)
    if atual.get('tipo_posto')!='Eletroposto' or not str(atual.get('mapbox_id','')).startswith('manual:eletroposto:'):
        raise ValueError('Correção restrita a eletroposto manual.')
    if any(normalizar(atual.get(k))!=normalizar(identidade[k]) for k in ('cidade','uf')):
        raise ValueError('Município do cadastro divergente.')
    if not rua_numero(atual.get('endereco')) or rua_numero(atual['endereco'])!=rua_numero(identidade['endereco']):
        raise ValueError('Logradouro e número do cadastro não confirmados pelo operador.')
    s=captura['fonte_operador']['estacao'];novo={'latitude':s['lat'],'longitude':s['lng']}
    metros=distancia(atual,novo)
    if metros>1000:raise ValueError('Deslocamento acima do limite de revisão.')
    return {'posto_id':atual['id'],'estado_anterior':atual,
        'alteracoes':novo if metros>1 else {},'deslocamento_m':round(metros,2),
        'fonte_principal':{k:captura[k] for k in ('url','html_sha256','consultado_em_utc')},
        'fonte_operador':c['proveniencia_operador'],
        'escopo':'Somente latitude/longitude. Nome, endereço, oferta, preço, Karma e vínculos preservados.'}


def gravar(cursor,plano):
    mudancas=plano['alteracoes']
    if not mudancas:return 0
    cursor.execute('UPDATE postos SET latitude=%s,longitude=%s WHERE id=%s AND mapbox_id=%s',
        (mudancas['latitude'],mudancas['longitude'],plano['posto_id'],plano['estado_anterior']['mapbox_id']))
    if cursor.rowcount!=1:raise ValueError('Cadastro mudou durante a correção.')
    cursor.execute('SELECT latitude,longitude FROM postos WHERE id=%s',(plano['posto_id'],))
    linha=cursor.fetchone()
    if not linha or distancia(linha,mudancas)>1:raise ValueError('Conferência do pino antes do commit divergiu.')
    return 1


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capturas',type=Path,required=True);p.add_argument('--fonte-id',type=int,required=True)
    p.add_argument('--posto-id',type=int,required=True);p.add_argument('--env-file',type=Path,required=True)
    p.add_argument('--banco',required=True);p.add_argument('--admin-id',type=int,required=True)
    p.add_argument('--plano',type=Path,required=True);p.add_argument('--aplicar',action='store_true')
    p.add_argument('--sha256');p.add_argument('--backup',type=Path);p.add_argument('--relatorio',type=Path)
    a=p.parse_args(argv);conn=None;tentado=False;confirmado=False
    try:
        if a.aplicar and not(a.sha256 and a.backup and a.relatorio):raise ValueError('Aplicação exige hash, backup e relatório novos.')
        saidas=[a.backup,a.relatorio] if a.aplicar else [a.plano]
        if any(x.exists() for x in saidas):raise ValueError('Use saídas novas.')
        caminhos=[*saidas,a.env_file,*([a.plano] if a.aplicar else [])]
        if len({x.resolve() for x in caminhos})!=len(caminhos):raise ValueError('Entradas e saídas devem ser distintas.')
        cfg=config_from_mapping({k:v for k,v in dotenv_values(a.env_file,interpolate=False).items() if v is not None})
        if cfg.database!=a.banco or a.banco!='litro_de_ouro':raise ValueError('Destino recusado.')
        os.environ['ADMIN_USUARIO_IDS']=dotenv_values(ROOT/'.env',interpolate=False).get('ADMIN_USUARIO_IDS') or ''
        if a.admin_id not in legado.administradores():raise ValueError('Administrador não autorizado.')
        linhas,_=capturas(a.capturas);linhas=[x for x in linhas if x.get('dados',{}).get('id')==a.fonte_id]
        if len(linhas)!=1:raise ValueError('Fonte principal não é única.')
        conn=get_db_connection(config=cfg,read_only=not a.aplicar)
        if a.aplicar:conn.begin()
        with conn.cursor() as c:
            if a.aplicar:
                c.execute('SELECT id FROM usuarios WHERE id=%s FOR UPDATE',(a.admin_id,))
                if not c.fetchone():raise ValueError('Administrador não encontrado.')
            c.execute('SELECT id,'+','.join(legado.COLUNAS)+' FROM postos WHERE id=%s'+(' FOR UPDATE' if a.aplicar else ''),(a.posto_id,))
            atual=c.fetchone()
            if not atual:raise ValueError('Cadastro não encontrado.')
            c.execute('SELECT id FROM postos WHERE mapbox_id=%s AND id<>%s'+(' FOR UPDATE' if a.aplicar else ''),
                ('manual:eletroposto:carregados_'+str(a.fonte_id),a.posto_id))
            if c.fetchone():raise ValueError('A fonte já identifica outro cadastro: conciliar a duplicidade antes de mover o pino.')
            plano=planejar(atual,linhas[0])
            plano['destino_sha256']=hashlib.sha256(legado.canonico([cfg.host,cfg.port,cfg.user,cfg.database]).encode()).hexdigest()
            if a.aplicar:
                bruto=a.plano.read_bytes()
                if hashlib.sha256(bruto).hexdigest()!=a.sha256:raise ValueError('Hash da prévia divergente.')
                esperado=json.loads(bruto);data=datetime.fromisoformat(esperado['gerado_em_utc'])
                if data.tzinfo is None or not datetime.now(timezone.utc)-timedelta(hours=24)<=data<=datetime.now(timezone.utc)+timedelta(minutes=5):raise ValueError('Prévia expirada.')
                if legado.canonico(esperado['plano'])!=legado.canonico(plano):raise ValueError('Fonte ou cadastro mudou: gerar nova prévia.')
                legado.salvar(a.backup,{'finalidade':'estado_anterior_pino','plano':plano,'plano_sha256':a.sha256})
                quantidade=gravar(c,plano)
                tentado=True;conn.commit();confirmado=True
                legado.salvar(a.relatorio,{'status':'aplicado','pinos_corrigidos':quantidade,'posto_id':a.posto_id,'precos_modificados':0,'karma_adicionado':0,'plano_sha256':a.sha256})
                print(json.dumps({'status':'aplicado','pinos_corrigidos':quantidade}))
            else:
                conn.rollback();sha=legado.salvar(a.plano,{'gerado_em_utc':datetime.now(timezone.utc).isoformat(),'plano':plano})
                print(json.dumps({'status':'previa','pinos_planejados':int(bool(plano['alteracoes'])),'plano_sha256':sha}))
        return 0
    except Exception as e:
        print(json.dumps({'status':'aplicado_relatorio_pendente' if confirmado else 'resultado_incerto' if tentado else 'interrompido',
            'erro_tipo':type(e).__name__,'motivo':str(e) if isinstance(e,ValueError) else 'Detalhes privados omitidos.'},ensure_ascii=False));return 2
    finally:
        if conn is not None:conn.rollback();conn.close()


if __name__=='__main__':raise SystemExit(main())
