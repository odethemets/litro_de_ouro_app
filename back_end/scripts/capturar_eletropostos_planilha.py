"""Lê a planilha sem executá-la e captura somente fatos públicos das URLs indicadas."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import requests

AGENTE='LitroDeOuro-Catalogo/1.0 (+https://github.com/odethemets/litro_de_ouro_app)'
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def ler_planilha(caminho):
    caminho=Path(caminho)
    if caminho.stat().st_size>5*1024**2: raise ValueError('Planilha acima do limite.')
    with ZipFile(caminho) as zipado:
        if sum(i.file_size for i in zipado.infolist())>20*1024**2: raise ValueError('Conteúdo acima do limite.')
        strings=[]
        if 'xl/sharedStrings.xml' in zipado.namelist():
            strings=[''.join(si.itertext()) for si in ET.fromstring(zipado.read('xl/sharedStrings.xml')).findall('m:si',NS)]
        sheet=ET.fromstring(zipado.read('xl/worksheets/sheet1.xml'))
        linhas=[]
        for row in sheet.findall('m:sheetData/m:row',NS):
            cells={}
            for cell in row.findall('m:c',NS):
                if cell.find('m:f',NS) is not None: raise ValueError('Fórmulas não são aceitas na fonte do cadastro.')
                chave=re.sub(r'\d','',cell.attrib['r']); node=cell.find('m:v',NS)
                valor=node.text if node is not None else None
                if cell.get('t')=='s' and valor is not None: valor=strings[int(valor)]
                elif cell.get('t')=='inlineStr':
                    inline=cell.find('m:is',NS); valor=''.join(inline.itertext()) if inline is not None else None
                cells[chave]=valor
            if row.attrib['r']=='1': continue
            url=cells.get('L','') or ''
            partes=urlsplit(url)
            if partes.scheme!='https' or partes.netloc!='carregados.com.br' or not re.fullmatch(r'/estacoes/[^/?#]+-\d+',partes.path):
                raise ValueError('URL de estação ausente ou não permitida.')
            linhas.append({'linha':int(row.attrib['r']),'ordem':cells.get('A'),'nome_planilha':cells.get('B'),
                'url':url,'campos_planilha':cells})
        if not 1<=len(linhas)<=200: raise ValueError('Quantidade de linhas fora do limite.')
        return linhas


class Pagina(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.scripts=[]; self.ativo=None; self.buf=''; self.textos=[]
    def handle_starttag(self,tag,attrs):
        if tag=='script': self.ativo=dict(attrs); self.buf=''
    def handle_data(self,texto):
        if self.ativo is not None: self.buf+=texto
        elif texto.strip(): self.textos.append(texto.strip())
    def handle_endtag(self,tag):
        if tag=='script' and self.ativo is not None:
            self.scripts.append((self.ativo,self.buf)); self.ativo=None


def extrair(html):
    # Dados da própria página entregue por HTTP; não executa JavaScript.
    pagina=Pagina(); pagina.feed(html)
    for _,script in pagina.scripts:
        match=re.fullmatch(r'window\.__reactRouterContext\.streamController\.enqueue\(("(?:\\.|[^"\\])*")\);?',script.strip(),re.S)
        if not match: continue
        array=json.loads(json.loads(match.group(1)))
        if not isinstance(array,list) or len(array)>30000: raise ValueError('Dados públicos incompatíveis.')
        def chave(k): return array[int(k[1:])] if re.fullmatch(r'_\d+',k) else k
        def resolver(indice,prof=0):
            if prof>20: raise ValueError('Dados públicos excessivamente aninhados.')
            if not isinstance(indice,int): return indice
            if indice<0: return None if indice==-5 else {'especial':indice}
            item=array[indice]
            if isinstance(item,dict): return {chave(k):resolver(v,prof+1) for k,v in item.items()}
            if isinstance(item,list):
                if item and isinstance(item[0],str):
                    if item[0] in ('D','Date'): return {'data':item[1]}
                    return {'tipo':item[0]}  # Não resolve objetos de runtime.
                return [resolver(v,prof+1) for v in item]
            return item
        for i,item in enumerate(array):
            if not isinstance(item,dict): continue
            keys={chave(k):v for k,v in item.items()}
            if not {'latitude','longitude','name','stations','id'}<=keys.keys(): continue
            campos=('id','name','displayName','address','displayAddress','latitude','longitude','hours','city','state','country',
                'priceKwh','activationPrice','priceKwhComment','hasDynamicPricing','chargingTariffs','chargingBusinesses',
                'chargingSiteDetails','chargingAccessHours','stations','openingTimes','isInactive','enabled',
                'isBlockedByAdmin','sourceUnderRepairAt','updatedAt','majorityNetworkId','reverseGeocodedAddressComponents',
                'averagePower','maxReportedPower')
            dados={k:resolver(keys[k]) for k in campos if k in keys}
            redes=[pagina.textos[j+1] for j,t in enumerate(pagina.textos[:-1]) if t=='Rede']
            dados['rede_publicada']=redes[0] if redes and len(redes[0])<=120 else None
            acessos={pagina.textos[j+1] for j,t in enumerate(pagina.textos[:-1]) if t=='Acesso'}
            dados['acesso_publicado']=next(iter(acessos)) if len(acessos)==1 else None
            return dados
    raise ValueError('Dados estruturados da estação não encontrados.')


def consultar(linha,pasta):
    match=re.search(r'-(\d+)$',urlsplit(linha['url']).path)
    if match is None: raise ValueError('URL sem identificador de estação.')
    chave=match.group(1)
    arquivo=pasta/(chave+'.json')
    if arquivo.exists(): return json.loads(arquivo.read_text(encoding='utf-8'))
    item={k:v for k,v in linha.items() if k!='campos_planilha'}
    item['consultado_em_utc']=datetime.now(timezone.utc).isoformat()
    try:
        with requests.get(linha['url'],timeout=(8,20),headers={'User-Agent':AGENTE},allow_redirects=False,stream=True) as resposta:
            item['http_status']=resposta.status_code
            if resposta.status_code!=200: raise ValueError('Página não respondeu 200.')
            partes=[]; total=0
            for parte in resposta.iter_content(65536):
                total+=len(parte)
                if total>3*1024**2: raise ValueError('Página acima do limite.')
                partes.append(parte)
            bruto=b''.join(partes)
            item['http_date']=resposta.headers.get('Date'); item['html_sha256']=hashlib.sha256(bruto).hexdigest()
            dados=extrair(bruto.decode('utf-8',errors='strict'))
            if str(dados['id'])!=chave: raise ValueError('ID da página difere da planilha.')
            item.update(status='ok',dados=dados)
    except Exception as erro: item.update(status='pendente',erro_tipo=type(erro).__name__)
    with arquivo.open('x',encoding='utf-8') as f: json.dump(item,f,ensure_ascii=False,indent=2)
    return item


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--planilha',type=Path,required=True)
    p.add_argument('--saida',type=Path,required=True); args=p.parse_args(argv)
    linhas=ler_planilha(args.planilha); args.saida.mkdir(parents=True,exist_ok=True)
    r=requests.get('https://carregados.com.br/robots.txt',timeout=(8,20),headers={'User-Agent':AGENTE})
    if r.status_code not in (200,404): raise ValueError('Não foi possível conferir robots.txt.')
    robos=RobotFileParser(); robos.parse(r.text.splitlines() if r.status_code==200 else [])
    if r.status_code==200 and any(not robos.can_fetch(AGENTE,l['url']) for l in linhas):
        raise ValueError('Coleta não permitida pelo robots.txt.')
    resultado=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        pendentes=[pool.submit(consultar,l,args.saida) for l in linhas]
        for futuro in as_completed(pendentes):
            resultado.append(futuro.result())
            if len(resultado)%10==0: print(json.dumps({'consultadas':len(resultado),'ok':sum(x['status']=='ok' for x in resultado)}),flush=True)
    resultado.sort(key=lambda x:x['linha'])
    manifesto={'planilha_sha256':hashlib.sha256(args.planilha.read_bytes()).hexdigest(),
        'linhas':len(linhas),'ok':sum(x['status']=='ok' for x in resultado),'estacoes':resultado}
    (args.saida/'manifesto.json').write_text(json.dumps(manifesto,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':'capturado','linhas':len(linhas),'ok':manifesto['ok']}))


if __name__=='__main__': main()
