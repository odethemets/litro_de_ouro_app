"""Seleção conservadora: identidade física prevalece sobre IDs de cada diretório."""
from difflib import SequenceMatcher
import math
import re
import unicodedata


def normalizar(texto):
    texto=unicodedata.normalize('NFKD',str(texto or '')).encode('ascii','ignore').decode().lower()
    return re.sub(r'\s+',' ',re.sub(r'[^a-z0-9 ]',' ',texto)).strip()


def tokens(nome):
    ignorar={'eletroposto','estacao','posto','carregamento','carregador','recarga','rapida','de','da','do',
        'das','dos','a','o','e','joao','pessoa','pb','kw','concessionaria','unidade','brasil'}
    return {t for t in normalizar(nome).split() if t not in ignorar and not re.fullmatch(r'\d+(?:kw)?',t)}


def distancia(a,b):
    x,y=math.radians(float(a['latitude'])),math.radians(float(b['latitude']))
    dx=y-x;dy=math.radians(float(b['longitude'])-float(a['longitude']))
    h=math.sin(dx/2)**2+math.cos(x)*math.cos(y)*math.sin(dy/2)**2
    return 6371000*2*math.asin(min(1,math.sqrt(h)))


def rua_numero(endereco):
    texto=normalizar(endereco)
    for longo,curto in (('avenida','av'),('rua','r'),('presidente','pres'),('doutor','dr'),('professor','prof')):
        texto=re.sub(r'\b'+longo+r'\b',curto,texto)
    # O endereço do catálogo é logradouro/número, sem cidade/CEP.
    numeros=list(re.finditer(r'\b\d{1,5}\b',texto))
    if not numeros: return None
    numero=numeros[-1]
    return texto[:numero.start()].strip(),numero.group()


def confrontar(novo,existentes):
    encontrados=[]
    for atual in existentes:
        if normalizar(atual.get('cidade'))!=normalizar(novo.get('cidade')) or atual.get('uf')!=novo.get('uf'): continue
        metros=distancia(novo,atual)
        a,b=tokens(novo['nome']),tokens(atual['nome'])
        comuns=a&b
        identidade=bool(novo.get('mapbox_id') and novo.get('mapbox_id')==atual.get('mapbox_id'))
        endereco=rua_numero(novo.get('endereco'))
        mesmo_endereco=bool(endereco and endereco==rua_numero(atual.get('endereco')))
        mesmo_nome=bool(a and a==b)
        similar=bool(len(comuns)>=2 and (a<=b or b<=a or SequenceMatcher(None,' '.join(sorted(a)),' '.join(sorted(b))).ratio()>=.75))
        motivo=None; estado='duplicado'
        if identidade: motivo='mesmo_identificador'
        elif mesmo_endereco: motivo='mesmo_logradouro_numero'
        elif metros<=150 and (mesmo_nome or similar): motivo='nome_e_localizacao'
        elif metros<=30 and comuns: motivo='nome_e_proximidade'
        elif metros<=60 or (metros<=2000 and (mesmo_nome or similar)):
            motivo='identidade_fisica_ambigua';estado='pendente'
        if motivo:
            encontrados.append({'estado':estado,'motivo':motivo,'id':atual.get('id'),
                'mapbox_id':atual.get('mapbox_id'),'nome':atual['nome'],'distancia_m':round(metros,2)})
    return encontrados


def endereco_catalogo(bruto):
    partes=re.split(r',\s*Jo[aã]o\s+Pessoa\s*-\s*(?:PB|Para[ií]ba)',str(bruto),maxsplit=1,flags=re.I)
    if len(partes)!=2: raise ValueError('Endereço não confirma João Pessoa/PB.')
    inicio=partes[0].strip()
    split=inicio.rsplit(' - ',1) if ' - ' in inicio else inicio.rsplit(',',1)
    if len(split)!=2 or not all(s.strip() for s in split): raise ValueError('Bairro não informado.')
    return split[0].strip(),split[1].strip()


HORARIOS={
    5688:'Seg-sex 08h-18h; sáb 08h-13h; dom fechado',
    7644:'Seg-sáb 07h-22h; dom 07h-20h',
    193:'Seg-sex 08h-18h; sáb 08h-12h',
    2076774:'Seg-sex 08h-18h; sáb 08h-13h',
}


def preparar_registro(captura):
    if captura.get('status')!='ok': raise ValueError('Fonte indisponível.')
    if captura.get('validacao_externa',{}).get('estado')=='divergente':
        raise ValueError('Endereço diverge de fonte oficial: não cadastrar sem localização consistente.')
    d=captura['dados']
    if d.get('isInactive') or d.get('isBlockedByAdmin') or d.get('sourceUnderRepairAt') or d.get('enabled') is not True:
        raise ValueError('Estação indisponível ou em manutenção na fonte.')
    lat,lng=d.get('latitude'),d.get('longitude')
    if type(lat) not in (int,float) or type(lng) not in (int,float) or not (-7.29<=lat<=-7.02 and -35<=lng<=-34.78):
        raise ValueError('Coordenadas não confirmam a área de João Pessoa.')
    endereco,bairro=endereco_catalogo(d.get('address'))
    horario=d.get('hours')
    if not horario or normalizar(horario) in ('9','a combinar') or normalizar(horario).startswith('ate as'):
        raise ValueError('Horário completo não informado.')
    horario=HORARIOS.get(d['id'],'; '.join(str(horario).splitlines()))
    if len(horario)>50: raise ValueError('Horário precisa de revisão de abreviação.')
    tarifa=d.get('priceKwh')
    if type(tarifa) not in (int,float) or not math.isfinite(tarifa) or not 0<=tarifa<=25:
        raise ValueError('Tarifa por kWh não informada.')
    carregadores=d.get('stations') or []
    conectores=[o for s in carregadores for o in s.get('outlets',[]) if o.get('connectorName') or o.get('connector')]
    potencias=[s.get('killowatts') for s in carregadores]+[o.get('kilowatts') for o in conectores]+[d.get('maxReportedPower')]
    if not conectores or not any(type(p) in (int,float) and math.isfinite(p) and p>0 for p in potencias):
        raise ValueError('Conector ou potência não informado.')
    rede=d.get('rede_publicada')
    nome=d.get('name') or d.get('displayName')
    if not isinstance(nome,str) or not 1<=len(nome)<=100: raise ValueError('Nome ausente ou longo.')
    return {'mapbox_id':'manual:eletroposto:carregados_'+str(d['id']),'nome':nome,
        'endereco':endereco,'bairro':bairro,'cidade':'João Pessoa','uf':'PB',
        'latitude':lat,'longitude':lng,'horario_funcionamento':horario,'tipo_posto':'Eletroposto',
        'marca':rede if rede and normalizar(rede) not in ('outro','outros') else None,'marca_origem':'manual',
        'oferta':{'combustivel_codigo':'recarga_eletrica','disponivel_manual':1,'disponivel_osm':None},
        'referencia_kwh':None}  # Tarifa externa fica na proveniência, não vira preço observado.
