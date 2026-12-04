"""Concilia fichas públicas arquivadas do rotas.ninja; sem rede ou banco."""
import argparse,json,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.importar_eletropostos_planilha import capturas
from services.fontes_eletropostos import combinar
from services.fontes_operadores import projetar
from services.fontes_rotas import combinar_rotas,ler_captura,ler_rotas,TIPO


def selecionar(principais,fontes):
    validas=[];urls=set()
    for fonte in fontes:
        ler_rotas(fonte)
        if fonte['url'] in urls:raise ValueError('Ficha adicional repetida.')
        urls.add(fonte['url']);validas.append(fonte)
    resultado={};decisoes=[]
    for original in principais:
        if original.get('status')!='ok':continue
        p=projetar(original,original['fonte_operador']) if original.get('fonte_operador') else original
        ident=str(p['dados']['id']);possiveis=[];conflitos=[]
        try:anterior=combinar(p,p['fonte_complementar']) if p.get('fonte_complementar') else {}
        except ValueError as erro:
            decisoes.append({'id_fonte':ident,'estado':'divergencia_preexistente','motivo':str(erro)});continue
        for f in validas:
            try:prova=combinar_rotas(p,f,anterior)
            except ValueError as erro:
                if str(erro) in ('Tarifas publicadas divergentes.','Endereços das fontes divergentes.','Complementos publicados divergentes.'):
                    conflitos.append({'url':f['url'],'motivo':str(erro)})
                continue
            possiveis.append((f,prova))
        if conflitos:decisoes.append({'id_fonte':ident,'estado':'divergencia','conflitos':conflitos})
        elif len(possiveis)==1:
            f,prova=possiveis[0];resultado[ident]=f
            decisoes.append({'id_fonte':ident,'estado':'complemento_adicional','proveniencia':prova})
        elif possiveis:decisoes.append({'id_fonte':ident,'estado':'identidade_nao_unica','urls':[f['url'] for f,_ in possiveis]})
        else:decisoes.append({'id_fonte':ident,'estado':'sem_complemento_adicional_seguro'})
    return {'versao':1,'tipo_fonte':TIPO,'fontes_por_id':resultado,'decisoes':decisoes}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for nome in ('capturas','fichas','saida'):p.add_argument('--'+nome,type=Path,required=True)
    a=p.parse_args(argv)
    if a.saida.exists():raise ValueError('Use uma saída nova.')
    fontes=[];rejeitadas=[]
    for meta in sorted(a.fichas.glob('rotas-*.json')):
        bruto=meta.with_suffix('.html')
        if not bruto.exists():continue
        d=json.loads(meta.read_text(encoding='utf-8'))
        if not isinstance(d,dict):continue
        try:f=ler_captura(bruto.read_bytes(),d);ler_rotas(f)
        except (ValueError,KeyError,TypeError) as erro:
            rejeitadas.append({'arquivo':meta.name,'motivo':str(erro)});continue
        fontes.append(f)
    linhas,_=capturas(a.capturas);r=selecionar(linhas,fontes);r['fichas_rejeitadas']=rejeitadas
    a.saida.parent.mkdir(parents=True,exist_ok=True)
    with a.saida.open('x',encoding='utf-8') as arquivo:json.dump(r,arquivo,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({'status':'preparado_sem_banco','fontes_utilizaveis':len(fontes),'contagem':dict(Counter(x['estado'] for x in r['decisoes']))}))
    return 0


if __name__=='__main__':raise SystemExit(main())
