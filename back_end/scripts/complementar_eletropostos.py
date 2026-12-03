"""Relaciona fontes já capturadas; não acessa rede ou banco, não inventa lacunas."""
import argparse,json
from pathlib import Path
from collections import Counter
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services.fontes_eletropostos import combinar,ler_vatts
from services.deduplicacao_eletropostos import distancia


def selecionar(principais,secundarias):
    aceitas={};decisoes=[]
    preparadas=[]
    for s in secundarias:
        try:preparadas.append((s,ler_vatts(s)))
        except (ValueError,KeyError,TypeError):continue
    for p in principais:
        if p.get('status')!='ok':continue
        ident=str(p['dados']['id']);possiveis=[];conflitos=[]
        for s,v in preparadas:
            if distancia(p['dados'],v)>60:continue
            try:c=combinar(p,s)
            except ValueError as e:
                if str(e) in ('Tarifas publicadas divergentes.','Endereços das fontes divergentes.'):
                    conflitos.append({'url':s['url'],'motivo':str(e)})
                continue
            possiveis.append((s,c))
        if conflitos:
            decisoes.append({'id_fonte':ident,'estado':'divergencia','conflitos':conflitos})
        elif len(possiveis)==1:
            s,c=possiveis[0]
            # Retém somente o objeto do estabelecimento e o horário alvo.
            copia={k:s[k] for k in ('url','status','http','consultado_em_utc','html_sha256')}
            copia['ld']=[d for d in s['ld'] if d.get('@type')=='LocalBusiness']
            copia['textos']=[t for t in s['textos'] if t.startswith('Horário informado: ')]
            aceitas[ident]=copia
            decisoes.append({'id_fonte':ident,'estado':'complemento','proveniencia':c})
        elif len(possiveis)>1:
            decisoes.append({'id_fonte':ident,'estado':'identidade_nao_unica','urls':[s['url'] for s,c in possiveis]})
        else:decisoes.append({'id_fonte':ident,'estado':'sem_complemento_seguro'})
    return {'versao':1,'tipo_fonte':'jsonld_vatts_com_fonte_principal_carregados',
        'fontes_por_id':aceitas,'decisoes':decisoes}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--principal',type=Path,required=True);p.add_argument('--vatts',type=Path,required=True);p.add_argument('--saida',type=Path,required=True)
    a=p.parse_args(argv)
    if a.saida.exists():p.error('Use uma saída nova.')
    principais=json.loads(a.principal.read_text(encoding='utf-8'))['estacoes']
    secundarias=json.loads(a.vatts.read_text(encoding='utf-8'))['estacoes']
    r=selecionar(principais,secundarias)
    a.saida.parent.mkdir(parents=True,exist_ok=True)
    with a.saida.open('x',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,indent=2)
    print(json.dumps({'status':'preparado_sem_banco','contagem':dict(Counter(x['estado'] for x in r['decisoes']))}))
    return 0


if __name__=='__main__':raise SystemExit(main())
