"""Limpeza offline: proteção, revisão, retomada e alvos locais confinados."""
import copy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
from typing import Any
import unittest
from unittest.mock import patch, MagicMock

from dropbox.exceptions import ApiError
from dropbox.files import LookupError
from services import retencao as r

AGORA=datetime(2026,12,2,tzinfo=timezone.utc)
VELHO=AGORA-timedelta(days=60)
CAMINHO='/litro_de_ouro_servicos/'+'a'*32+'.jpg'


class Cursor:
    def __init__(self,conn): self.conn=conn; self.resposta=None
    def __enter__(self): return self
    def __exit__(self,*_): return False
    def execute(self,sql,args=()):
        q=' '.join(sql.lower().split()); c=self.conn
        if q.startswith('select estado,contexto'): self.resposta=c.work.get(args[0])
        elif q.startswith('select id,estado'): self.resposta=c.pedido
        elif q.startswith('insert into retencao_arquivos'):
            c.work[args[0]]={'estado':'planejado','contexto':args[4]}
        elif q.startswith('update retencao_arquivos set contexto'): c.work[args[1]]['contexto']=args[0]
        elif q.startswith('update retencao_arquivos'):
            if c.falhar: raise RuntimeError('falha-banco-offline')
            c.work[args[0]]['estado']='removido'
        elif q.startswith('select id,foto_url'):
            self.resposta=[{'id':i,'foto_url':url} for i,url in c.work.get('precos',{}).items() if url in args]
        elif q.startswith('select foto_url'): self.resposta={'foto_url':c.work['precos'][args[0]]}
        elif q.startswith('update registos_preco'): c.work['precos'][args[0]]=None
        else: raise AssertionError(q)
    def fetchone(self): return self.resposta
    def fetchall(self): return self.resposta


class Banco:
    def __init__(self):
        self.salvo={}; self.work={}; self.falhar=False
        self.pedido: dict[str,Any] | None=None
    def cursor(self): return Cursor(self)
    def commit(self): self.salvo=copy.deepcopy(self.work)
    def rollback(self): self.work=copy.deepcopy(self.salvo)


class Dropbox:
    def __init__(self):
        self.meta=NS(path_lower=CAMINHO,rev='123456789',server_modified=VELHO)
        self.removidos=[]
    def files_get_metadata(self,path):
        if not self.meta: raise ApiError('offline',LookupError.not_found,None,None)
        return self.meta
    def files_delete_v2(self,path,parent_rev):
        assert self.meta is not None
        assert parent_rev==self.meta.rev
        self.removidos.append((path,parent_rev)); self.meta=None
    def files_list_folder(self,path,**_):
        return NS(entries=[self.meta] if path.endswith('servicos') and self.meta else [],has_more=False)
    def files_list_folder_continue(self,cursor) -> NS:
        raise AssertionError('Paginação inesperada')
    def sharing_list_shared_links(self,**kwargs):
        return NS(has_more=False,links=[NS(url='https://www.dropbox.com/s/offline/foto.jpg?dl=0')])


class RetencaoTests(unittest.TestCase):
    def setUp(self): self.banco=Banco(); self.dropbox=Dropbox()
    def item(self): return r.planejar_imagens(self.banco,self.dropbox,agora=AGORA)[0]
    def test_pendente_e_data_desconhecida_protegidas(self):
        for estado,data in [('pendente',VELHO),('aprovado',None),('rejeitado',AGORA)]:
            self.banco.pedido={'id':1,'estado':estado,'revisado_em':data}
            self.assertEqual(r.planejar_imagens(self.banco,self.dropbox,agora=AGORA),[])
    def test_revisada_expira_pelo_relogio_da_revisao(self):
        self.banco.pedido={'id':1,'estado':'rejeitado','revisado_em':VELHO}
        self.assertEqual(self.item()['contexto'],{'solicitacao_id':1})
        self.assertTrue(r.foto_expirada(self.banco.pedido,agora=AGORA))
    def test_orfao_tem_carencia_e_previa_nao_remove(self):
        self.item(); self.assertEqual(self.dropbox.removidos,[])
        assert self.dropbox.meta is not None
        self.dropbox.meta.server_modified=AGORA-timedelta(days=6)
        self.assertEqual(r.planejar_imagens(self.banco,self.dropbox,agora=AGORA),[])
    def test_versao_alterada_impede_exclusao(self):
        item=self.item()
        assert self.dropbox.meta is not None
        self.dropbox.meta.rev='987654321'
        with self.assertRaises(ValueError): r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA)
        self.assertEqual(self.dropbox.removidos,[])
    def test_revisao_mudou_para_pendente_apos_previa(self):
        item=self.item(); self.banco.pedido={'id':1,'estado':'pendente','revisado_em':VELHO}
        with self.assertRaises(ValueError): r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA)
        self.assertEqual(self.dropbox.removidos,[])
    def test_retomada_apos_remocao_externa_antes_do_commit(self):
        item=self.item(); self.banco.falhar=True
        with self.assertRaises(RuntimeError): r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA)
        self.assertEqual(self.banco.salvo[item['id']]['estado'],'planejado')
        self.banco.falhar=False
        self.assertTrue(r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA))
        self.assertFalse(r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA))
        self.assertEqual(len(self.dropbox.removidos),1)
    def test_nao_remove_pastas_nem_caminhos_forjados(self):
        item=self.item(); item['caminho']='/outros/arquivo.jpg'
        with self.assertRaises(ValueError): r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA)
        self.assertEqual(self.dropbox.removidos,[])
    def test_paginacao_dropbox_limitada(self):
        self.dropbox.files_list_folder=lambda *a,**k:NS(entries=[],has_more=True,cursor='continua')
        self.dropbox.files_list_folder_continue=lambda cursor:NS(entries=[],has_more=True,cursor='continua')
        with self.assertRaises(ValueError): self.item()
        self.assertEqual(self.dropbox.removidos,[])
    def test_configuracao_fora_dos_limites_recusada(self):
        for kwargs in ({'imagens_dias':1},{'backups_minimos':1},{'orfaos_dias':0}):
            with self.assertRaises(ValueError): r.Politica(**kwargs)
    def test_totem_desvincula_url_mas_preserva_preco(self):
        assert self.dropbox.meta is not None
        self.dropbox.meta.path_lower='/litro_de_ouro_totens/totem_'+'a'*32+'.jpg'
        url='https://www.dropbox.com/s/offline/foto.jpg?raw=1'
        self.banco.work['precos']={7:url,8:'https://exemplo.invalid/outra.jpg'}
        self.banco.commit()
        with self.banco.cursor() as cursor:
            contexto=r.contexto_imagem(cursor,self.dropbox,'totem',self.dropbox.meta,r.Politica(),AGORA)
        item={'categoria':'totem','caminho':self.dropbox.meta.path_lower,'versao':self.dropbox.meta.rev,'contexto':contexto}
        item['id']=r.identificador(item)
        self.assertTrue(r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA))
        self.assertIsNone(self.banco.salvo['precos'][7]); self.assertEqual(len(self.banco.salvo['precos']),2)
        self.assertEqual(self.banco.salvo['precos'][8],'https://exemplo.invalid/outra.jpg')
    def test_recibos_de_limpeza_expiram_so_apos_remocao_confirmada(self):
        conn=MagicMock(); cursor=conn.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value=[{'id':'a'*64}]; cursor.rowcount=1
        self.assertEqual(r.limpar_recibos(conn,agora=AGORA,limite=25),1)
        sql,args=cursor.execute.call_args.args
        self.assertIn("estado='removido'",sql); self.assertIn('removido_em<',sql)
        self.assertEqual(args[1],(AGORA-timedelta(days=90)).replace(tzinfo=None))

    def test_totem_moderno_reconhece_url_direta_e_url_original(self):
        assert self.dropbox.meta is not None
        self.dropbox.meta.path_lower='/litro_de_ouro_totens/totem_'+'b'*32+'.jpg'
        base='https://www.dropbox.com/scl/fi/offline/foto.jpg?rlkey=chave-sintetica&'
        self.dropbox.sharing_list_shared_links=lambda **_:NS(has_more=False,links=[NS(url=base+'dl=0')])
        self.banco.work['precos']={7:base+'raw=1',8:base+'dl=0',9:'https://exemplo.invalid/outra.jpg'}
        self.banco.commit()
        with self.banco.cursor() as cursor:
            contexto=r.contexto_imagem(cursor,self.dropbox,'totem',self.dropbox.meta,r.Politica(),AGORA)
        assert contexto is not None
        self.assertEqual({v['id'] for v in contexto['registos']},{7,8})
        item={'categoria':'totem','caminho':self.dropbox.meta.path_lower,'versao':self.dropbox.meta.rev,'contexto':contexto}
        item['id']=r.identificador(item)
        self.assertTrue(r.aplicar_imagem(self.banco,self.dropbox,item,agora=AGORA))
        self.assertIsNone(self.banco.salvo['precos'][7]);self.assertIsNone(self.banco.salvo['precos'][8])
        self.assertEqual(self.banco.salvo['precos'][9],'https://exemplo.invalid/outra.jpg')
        self.assertEqual(len(self.banco.salvo['precos']),3)
    def test_backups_preserva_recentes_e_confere_hash(self):
        with tempfile.TemporaryDirectory() as pasta:
            root=Path(pasta)
            for i in range(5):
                p=root/f'tidb_{i}.sql'; p.write_text(str(i)); t=(VELHO+timedelta(days=i)).timestamp(); os.utime(p,(t,t))
            (root/'nao-backup.sql').write_text('protegido')
            itens=r.planejar_backups(root,agora=AGORA)
            self.assertEqual(len(itens),3)
            self.assertEqual({Path(i['caminho']).name for i in itens},{'tidb_0.sql','tidb_1.sql','tidb_2.sql'})
            adulterado=Path(itens[0]['caminho']); adulterado.write_text('alterado')
            with self.assertRaises(ValueError): r.aplicar_backup(root,itens[0])
            r.aplicar_backup(root,itens[1]); self.assertFalse(Path(itens[1]['caminho']).exists())
            self.assertTrue((root/'nao-backup.sql').exists())
    def test_backup_fora_da_raiz_recusado(self):
        with tempfile.TemporaryDirectory() as pasta:
            root=Path(pasta); (root/'permitida').mkdir(); outro=root/'tidb_fora.sql'; outro.write_text('fora')
            item={'caminho':str(outro),'mtime_ns':outro.stat().st_mtime_ns,'sha256':r.hash_arquivo(outro)}
            with self.assertRaises(ValueError): r.aplicar_backup(root/'permitida',item)
            self.assertTrue(outro.exists())


if __name__=='__main__': unittest.main()
