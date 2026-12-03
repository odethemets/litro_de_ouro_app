"""Relaciona o JSON público oficial VAPT à captura principal; não usa rede ou banco."""
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services.fontes_operadores import projetar


def selecionar(principais,documento,meta):
    if not isinstance(documento.get('stations'),list) or not 1<=len(documento['stations'])<=500:
        raise ValueError('Lista do operador inválida.')
    estacoes=documento['stations']
    if len({s['id'] for s in estacoes})!=len(estacoes) or documento.get('total_sites')!=len(estacoes):
        raise ValueError('Identificadores ou contagem do operador divergentes.')
    aceitas={};decisoes=[];compostas=[]
    for p in principais:
        candidatas=[]
        if p.get('status')=='ok':
            for s in estacoes:
                if s.get('city')!='João Pessoa' or s.get('uf')!='PB':continue
                f={**{k:meta[k] for k in ('url','http','html_sha256','consultado_em_utc')},'gerado_em':documento['generated_at'],'estacao':s}
                try:c=projetar(p,f)
                except ValueError:continue
                candidatas.append((f,c))
        if len(candidatas)==1:
            f,c=candidatas[0];ident=str(p['dados']['id']);aceitas[ident]=f;compostas.append(c)
            decisoes.append({'id_fonte':ident,'estado':'operador_confirmado','proveniencia':c['proveniencia_operador']})
        else:
            compostas.append(p)
            decisoes.append({'id_fonte':str(p.get('dados',{}).get('id')),'estado':'identidade_nao_unica' if candidatas else 'sem_vinculo_seguro'})
    return {'versao':1,'tipo_fonte':'mapa_publico_oficial_vapt','fontes_por_id':aceitas,'decisoes':decisoes},compostas


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for nome in ('principal','arquivo','metadados','saida','saida-composta'):p.add_argument('--'+nome,type=Path,required=True)
    a=p.parse_args(argv)
    if a.saida.exists() or a.saida_composta.exists():raise ValueError('Use saídas novas.')
    bruto=a.arquivo.read_bytes()
    if not bruto or len(bruto)>3*1024**2:raise ValueError('Arquivo do operador acima do limite.')
    meta=json.loads(a.metadados.read_text(encoding='utf-8'))
    if hashlib.sha256(bruto).hexdigest()!=meta.get('html_sha256'):raise ValueError('Hash do operador divergente.')
    doc=json.loads(bruto);principal=json.loads(a.principal.read_text(encoding='utf-8'))
    resultado,compostas=selecionar(principal['estacoes'],doc,meta)
    for destino,d in ((a.saida,resultado),(a.saida_composta,{**principal,'tipo_fonte':'carregados_com_projecao_documentada_do_operador','estacoes':compostas})):
        destino.parent.mkdir(parents=True,exist_ok=True)
        with destino.open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({'status':'preparado_sem_banco','vinculos_operador':len(resultado['fontes_por_id'])}))
    return 0


if __name__=='__main__':raise SystemExit(main())
