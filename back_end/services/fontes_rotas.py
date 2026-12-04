"""Complementos do diretório rotas.ninja; sem executar JavaScript ou presumir acesso."""
from datetime import datetime,timedelta,timezone
from html.parser import HTMLParser
import hashlib,json,math,re
from urllib.parse import urlsplit

from services.deduplicacao_eletropostos import normalizar
from services.fontes_eletropostos import combinar_campos

TIPO='rotas_ninja_ficha_publica'
PREFIXO='window.__INITIAL_CHARGER__='


def sem_repetidas(pares):
    resultado={}
    for chave,valor in pares:
        if chave in resultado:raise ValueError('Chave repetida na ficha.')
        resultado[chave]=valor
    return resultado


def constante_invalida(_valor):
    raise ValueError('Número não finito na ficha.')


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__();self.dentro=False;self.partes=[];self.registros=[]
    def handle_starttag(self,tag,attrs):
        if tag=='script':self.dentro=True;self.partes=[]
    def handle_data(self,texto):
        if self.dentro:self.partes.append(texto)
    def handle_endtag(self,tag):
        if tag=='script' and self.dentro:
            texto=''.join(self.partes).strip()
            if texto.startswith(PREFIXO):
                valor,usado=json.JSONDecoder(object_pairs_hook=sem_repetidas,parse_constant=constante_invalida).raw_decode(texto[len(PREFIXO):])
                if texto[len(PREFIXO)+usado:].strip() not in ('',';'):
                    raise ValueError('Registro da ficha contém código adicional.')
                self.registros.append(valor)
            self.dentro=False


def ler_captura(bruto,metadados):
    if not bruto or len(bruto)>3*1024**2:raise ValueError('Ficha vazia ou acima do limite.')
    if hashlib.sha256(bruto).hexdigest()!=metadados.get('html_sha256'):
        raise ValueError('Hash da ficha divergente.')
    parser=Scripts();parser.feed(bruto.decode('utf-8'))
    if len(parser.registros)!=1 or not isinstance(parser.registros[0],dict):
        raise ValueError('Identidade da ficha não é única.')
    return {**{k:metadados[k] for k in ('url','status','http','html_sha256','consultado_em_utc')},
        'tipo_fonte':TIPO,'registro':parser.registros[0]}


def ler_rotas(fonte,agora=None):
    u=urlsplit(fonte.get('url',''))
    m=re.fullmatch(r'/carregador/([1-9][0-9]*)-[a-z0-9-]+',u.path)
    if u.scheme!='https' or u.netloc!='rotas.ninja' or not m or u.query or u.fragment:
        raise ValueError('URL da ficha não permitida.')
    if fonte.get('tipo_fonte')!=TIPO or fonte.get('status')!='ok' or fonte.get('http')!=200 or not re.fullmatch(r'[0-9a-f]{64}',fonte.get('html_sha256','')):
        raise ValueError('Captura da ficha não conferida.')
    agora=agora or datetime.now(timezone.utc);consulta=datetime.fromisoformat(fonte['consultado_em_utc'])
    if consulta.tzinfo is None or not agora-timedelta(hours=48)<=consulta<=agora+timedelta(minutes=5):
        raise ValueError('Captura da ficha expirada.')
    d=fonte['registro']
    if not isinstance(d,dict):raise ValueError('Registro da ficha inválido.')
    if type(d.get('id')) is not int or d['id']!=int(m[1]):raise ValueError('Identificador da ficha divergente.')
    if not isinstance(d.get('name'),str) or not 1<=len(d['name'])<=150:raise ValueError('Nome da ficha inválido.')
    lat,lon=d.get('lat'),d.get('lng')
    if isinstance(lat,bool) or not isinstance(lat,(int,float)) or isinstance(lon,bool) or not isinstance(lon,(int,float)):
        raise ValueError('Coordenadas da ficha inválidas.')
    if not math.isfinite(lat) or not math.isfinite(lon) or not(-7.29<=lat<=-7.02 and -35<=lon<=-34.78):
        raise ValueError('Coordenadas da ficha inválidas.')
    if d.get('isOperational') is not True or any(d.get(k) is not False for k in ('comingSoon','underRepair','permanentlyClosed')):
        raise ValueError('Estação sem disponibilidade confirmada na ficha.')
    if d.get('hasLiveData') is not True or d.get('liveStatus') not in ('available','occupied','charging','busy'):
        raise ValueError('Ficha sem dados de operação utilizáveis.')
    preco=d.get('livePricing') or {}
    if not isinstance(preco,dict):raise ValueError('Tarifa da ficha inválida.')
    tarifa=preco.get('perKwh')
    if tarifa is not None:
        if preco.get('currency')!='BRL' or type(tarifa) not in (int,float) or not math.isfinite(tarifa) or not 0<=tarifa<=25 or type(d.get('pricePerKwh')) not in (int,float) or d.get('pricePerKwh')!=tarifa:
            raise ValueError('Tarifa da ficha ausente ou conflitante.')
    horario=None;ignorados={};texto=normalizar(d.get('hours'))
    if texto=='todos os dias 24h':
        if d.get('open247') is True:horario='24h'
        else:ignorados['horario']='Texto 24h sem confirmação consistente da flag open247; não utilizado.'
    elif texto:
        h=re.fullmatch(r'todos os dias das (\d{2})h as (\d{2})h',texto)
        if h and d.get('open247') is False and all(0<=int(v)<=23 for v in h.groups()) and h[1]!=h[2]:
            horario='Diário '+h[1]+'h-'+h[2]+'h'
        else:ignorados['horario']='Intervalo não interpretado sem suposição.'
    return {'nome':d['name'],'endereco':d.get('address'),'latitude':lat,'longitude':lon,
        'horario':horario,'tarifa':tarifa,'potencia_kw':None,
        **{k:fonte[k] for k in ('url','html_sha256','consultado_em_utc')},'campos_ignorados':ignorados}


def combinar_rotas(principal,fonte,anterior=None,agora=None):
    if normalizar(principal['dados'].get('acesso_publicado'))!='publico':
        raise ValueError('Acesso público principal não confirmado.')
    v=ler_rotas(fonte,agora);novo=combinar_campos(principal,v);anterior=anterior or {}
    campos=dict(anterior.get('campos',{}))
    for chave,valor in novo['campos'].items():
        if chave in campos and campos[chave]!=valor:raise ValueError('Complementos publicados divergentes.')
        campos[chave]=valor
    acrescentados={k:v for k,v in novo['campos'].items() if k not in anterior.get('campos',{})}
    if not acrescentados:raise ValueError('Sem campo adicional confirmado.')
    prova={**novo,'tipo_fonte':TIPO,'campos_acrescentados':acrescentados,'campos_ignorados':v['campos_ignorados'],
        'limite':'Diretório secundário; captura pública não representa disponibilidade futura nem inspeção humana.'}
    return {**anterior,'campos':campos,'fontes_adicionais':[prova]}
