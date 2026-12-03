"""Retenção limitada, com prévia, revisão de versão e retomada após falha."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from services.links_dropbox import url_imagem

PASTAS = {'servico': '/litro_de_ouro_servicos', 'totem': '/litro_de_ouro_totens'}


@dataclass(frozen=True)
class Politica:
    imagens_dias: int = 30
    backups_dias: int = 30
    orfaos_dias: int = 7
    backups_minimos: int = 2
    recibos_limpeza_dias: int = 90

    def __post_init__(self):
        if any(type(v) is not int or not 7 <= v <= 3650 for v in (self.imagens_dias,self.backups_dias,self.orfaos_dias,self.recibos_limpeza_dias)):
            raise ValueError('Retenção deve ficar entre 7 e 3650 dias.')
        if type(self.backups_minimos) is not int or not 2 <= self.backups_minimos <= 100:
            raise ValueError('Preserve de 2 a 100 backups recentes.')


def politica_env(env):
    return Politica(*(int(env.get(k, d)) for k,d in (
        ('RETENCAO_IMAGENS_DIAS',30),('RETENCAO_BACKUPS_DIAS',30),
        ('RETENCAO_ORFAOS_DIAS',7),('RETENCAO_BACKUPS_MINIMOS',2),('RETENCAO_RECIBOS_LIMPEZA_DIAS',90))))


def utc(valor):
    # Apenas relógios UTC comprovados: metadados Dropbox ou colunas de revisão.
    if not isinstance(valor,datetime): raise ValueError('Data de retenção desconhecida.')
    return valor.replace(tzinfo=timezone.utc) if valor.tzinfo is None else valor.astimezone(timezone.utc)


def foto_expirada(item, politica=None, agora=None):
    politica=politica or Politica()
    if item.get('estado') == 'pendente': return False
    data=item.get('revisado_em')
    if not isinstance(data,datetime): return False  # Sem origem, não inventa prazo.
    return utc(data) < (agora or datetime.now(timezone.utc))-timedelta(days=politica.imagens_dias)


def hash_texto(valor): return hashlib.sha256(valor.encode()).hexdigest()


def caminho_imagem(categoria,caminho):
    pasta=PASTAS.get(categoria)
    padrao=r'[a-f0-9]{32}\.jpg' if categoria=='servico' else r'totem_[a-f0-9]{32}\.(?:jpg|jpeg|png)'
    if not pasta or not isinstance(caminho,str) or not re.fullmatch(re.escape(pasta)+'/'+padrao,caminho):
        raise ValueError('Caminho fora das pastas de evidências.')
    return caminho


def identificador(item): return hash_texto(item['categoria']+'|'+item['caminho']+'|'+item['versao'])


def ausente(erro):
    from dropbox.exceptions import ApiError
    if not isinstance(erro,ApiError): return False
    falha=erro.error
    if hasattr(falha,'is_path_lookup') and falha.is_path_lookup(): falha=falha.get_path_lookup()
    elif hasattr(falha,'is_path') and falha.is_path(): falha=falha.get_path()
    return hasattr(falha,'is_not_found') and falha.is_not_found()


def contexto_imagem(cursor,cliente,categoria,meta,politica,agora):
    caminho=caminho_imagem(categoria,meta.path_lower)
    data=utc(meta.server_modified)
    if data > agora: return None
    if categoria=='servico':
        cursor.execute('SELECT id,estado,revisado_em FROM solicitacoes_servicos WHERE foto_arquivo=%s', (Path(caminho).name,))
        pedido=cursor.fetchone()
        if pedido:
            if not foto_expirada(pedido,politica,agora) or data >= agora-timedelta(days=politica.imagens_dias): return None
            return {'solicitacao_id':pedido['id']}
        return {} if data < agora-timedelta(days=politica.orfaos_dias) else None
    if data >= agora-timedelta(days=politica.imagens_dias): return None
    links=cliente.sharing_list_shared_links(path=caminho,direct_only=True)
    if links.has_more: raise ValueError('Quantidade de links excede o limite de conferência.')
    urls=set()
    for link in links.links:
        url=getattr(link,'url',None)
        if isinstance(url,str) and len(url)<=500:
            urls.update((url,url_imagem(url),url.replace('?dl=0','?raw=1')))
    refs=[]
    if urls:
        marcas=','.join(['%s']*len(urls))
        cursor.execute('SELECT id,foto_url FROM registos_preco WHERE foto_url IN ('+marcas+')',tuple(sorted(urls)))
        refs=[{'id':r['id'],'hash_url':hash_texto(r['foto_url'])} for r in cursor.fetchall()]
    return {'registos':refs}


def planejar_imagens(conn,cliente,politica=None,agora=None,limite=100):
    politica=politica or Politica(); agora=agora or datetime.now(timezone.utc)
    if type(limite) is not int or not 1<=limite<=100: raise ValueError('Limite de limpeza inválido.')
    candidatos=[]; lidos=0
    with conn.cursor() as cursor:
        for categoria,pasta in PASTAS.items():
            try: pagina=cliente.files_list_folder(pasta,recursive=False,limit=200)
            except Exception as erro:
                if ausente(erro): continue
                raise
            for _ in range(25):
                for meta in pagina.entries:
                    lidos+=1
                    if lidos>5000: raise ValueError('Listagem acima do limite.')
                    if not getattr(meta,'rev',None): continue  # Nunca remove pasta.
                    try: caminho_imagem(categoria,meta.path_lower)
                    except ValueError: continue
                    contexto=contexto_imagem(cursor,cliente,categoria,meta,politica,agora)
                    if contexto is not None:
                        item={'categoria':categoria,'caminho':meta.path_lower,'versao':meta.rev,'contexto':contexto}
                        item['id']=identificador(item); candidatos.append(item)
                if not pagina.has_more: break
                pagina=cliente.files_list_folder_continue(pagina.cursor)
            else: raise ValueError('Listagem de imagens incompleta.')
    return candidatos[:limite]


def pendentes(conn,limite):
    with conn.cursor() as cursor:
        cursor.execute("SELECT id,categoria,caminho,versao,contexto FROM retencao_arquivos WHERE estado='planejado' ORDER BY id LIMIT %s",(limite,))
        rows=list(cursor.fetchall())
    for row in rows:
        if isinstance(row['contexto'],(str,bytes)): row['contexto']=json.loads(row['contexto'])
    return rows


def aplicar_imagem(conn,cliente,item,politica=None,agora=None):
    politica=politica or Politica(); agora=agora or datetime.now(timezone.utc)
    caminho=caminho_imagem(item['categoria'],item['caminho'])
    if item['id']!=identificador(item) or not isinstance(item['versao'],str) or not item['versao']:
        raise ValueError('Identidade do arquivo divergente.')
    with conn.cursor() as cursor:
        cursor.execute('SELECT estado,contexto FROM retencao_arquivos WHERE id=%s FOR UPDATE',(item['id'],))
        recibo=cursor.fetchone()
        if recibo and recibo['estado']=='removido':
            conn.rollback(); return False
        try: meta=cliente.files_get_metadata(caminho)
        except Exception as erro:
            if not recibo or not ausente(erro): conn.rollback(); raise
            meta=None  # Retoma exclusão externa já confirmada/perdida antes do commit.
        if meta is not None:
            if getattr(meta,'rev',None)!=item['versao']: raise ValueError('Versão da imagem alterada.')
            contexto=contexto_imagem(cursor,cliente,item['categoria'],meta,politica,agora)
            if contexto is None:
                raise ValueError('Imagem deixou de ser elegível.')
        else:
            contexto=recibo['contexto']
            if isinstance(contexto,(str,bytes)): contexto=json.loads(contexto)
        if not recibo:
            cursor.execute("""INSERT INTO retencao_arquivos(id,categoria,caminho,versao,contexto,estado,criado_em)
                VALUES(%s,%s,%s,%s,%s,'planejado',UTC_TIMESTAMP())""",
                (item['id'],item['categoria'],caminho,item['versao'],json.dumps(contexto)))
        else:
            cursor.execute('UPDATE retencao_arquivos SET contexto=%s WHERE id=%s',(json.dumps(contexto),item['id']))
    conn.commit()  # Primeiro confirma a intenção recuperável; só então toca no provedor.
    if meta is not None:
        try: cliente.files_delete_v2(caminho,parent_rev=item['versao'])
        except Exception as erro:
            if not ausente(erro): raise
    try:
        with conn.cursor() as cursor:
            for ref in contexto.get('registos',[]):
                cursor.execute('SELECT foto_url FROM registos_preco WHERE id=%s FOR UPDATE',(ref['id'],))
                row=cursor.fetchone()
                if row and row['foto_url'] and hash_texto(row['foto_url'])==ref['hash_url']:
                    cursor.execute('UPDATE registos_preco SET foto_url=NULL WHERE id=%s AND foto_url=%s',(ref['id'],row['foto_url']))
            cursor.execute("UPDATE retencao_arquivos SET estado='removido',removido_em=UTC_TIMESTAMP() WHERE id=%s",(item['id'],))
        conn.commit()
    except Exception:
        conn.rollback(); raise
    return True


def hash_arquivo(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for parte in iter(lambda:stream.read(1024*1024),b''): digest.update(parte)
    return digest.hexdigest()


def limpar_recibos(conn,politica=None,agora=None,limite=100):
    politica=politica or Politica(); agora=agora or datetime.now(timezone.utc)
    if type(limite) is not int or not 1<=limite<=100: raise ValueError('Limite inválido.')
    corte=(agora-timedelta(days=politica.recibos_limpeza_dias)).replace(tzinfo=None)
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM retencao_arquivos WHERE estado='removido' AND removido_em<%s ORDER BY removido_em,id LIMIT %s",(corte,limite))
            ids=[row['id'] for row in cursor.fetchall()]
            total=0
            for identificador in ids:
                cursor.execute("DELETE FROM retencao_arquivos WHERE id=%s AND estado='removido' AND removido_em<%s",(identificador,corte))
                total+=cursor.rowcount
        conn.commit(); return total
    except Exception:
        conn.rollback(); raise


def planejar_backups(pasta,politica=None,agora=None,limite=100):
    politica=politica or Politica(); agora=agora or datetime.now(timezone.utc)
    root=Path(pasta).resolve(strict=True)
    if not root.is_dir() or not 1<=limite<=100: raise ValueError('Pasta ou limite inválido.')
    arquivos=[]
    for numero,path in enumerate(root.rglob('*')):
        if numero>=5000: raise ValueError('Pasta de backups acima do limite.')
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root): continue
        if any(p.is_symlink() for p in path.parents if p!=root and root in p.parents): continue
        if not re.fullmatch(r'(?:aiven_|tidb_|backup[-_]|osm[-_]backup[-_]).+\.(?:sql|json|sql\.gz)',path.name): continue
        if path.stat().st_size>2*1024**3: continue
        arquivos.append(path)
    arquivos.sort(key=lambda p:p.stat().st_mtime_ns,reverse=True)
    candidatos=[]
    # Preserva os dois mais recentes de cada família/tipo, inclusive antigos.
    familias={}
    for path in arquivos:
        familia=(path.name.split('_')[0].split('-')[0],''.join(path.suffixes))
        familias[familia]=familias.get(familia,0)+1
        info=path.stat()
        if familias[familia]<=politica.backups_minimos or info.st_mtime>= (agora-timedelta(days=politica.backups_dias)).timestamp(): continue
        candidatos.append({'caminho':str(path),'mtime_ns':info.st_mtime_ns,'sha256':hash_arquivo(path)})
        if len(candidatos)>=limite: break
    return candidatos


def aplicar_backup(pasta,item):
    root=Path(pasta).resolve(strict=True); path=Path(item['caminho'])
    # Verificação do alvo absoluto antes de qualquer remoção; nunca recursiva.
    if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root) or not path.is_file():
        raise ValueError('Backup fora da pasta autorizada.')
    antes=path.stat()
    if antes.st_mtime_ns!=item['mtime_ns'] or hash_arquivo(path)!=item['sha256'] or path.stat().st_mtime_ns!=antes.st_mtime_ns:
        raise ValueError('Backup alterado após a prévia.')
    path.unlink()
