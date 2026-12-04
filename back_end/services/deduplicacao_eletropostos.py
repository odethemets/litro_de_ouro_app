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
    for longo,curto in (('avenida','av'),('rua','r'),('presidente','pres'),('doutor','dr'),('professor','prof'),
        ('deputado','dep'),('engenheiro','eng'),('coronel','cel'),('general','gen'),('governador','gov')):
        texto=re.sub(r'\b'+longo+r'\b',curto,texto)
    # O endereço do catálogo é logradouro/número, sem cidade/CEP.
    numeros=list(re.finditer(r'\b\d{1,5}\b',texto))
    if not numeros: return None
    numero=numeros[-1]
    return texto[:numero.start()].strip(),numero.group()


def confrontar(novo,existentes):
    encontrados=[];identificadores=[]
    for atual in existentes:
        metros=distancia(novo,atual)
        identidade=bool(novo.get('mapbox_id') and novo.get('mapbox_id')==atual.get('mapbox_id'))
        conflito_municipio=any(normalizar(atual.get(k)) and normalizar(novo.get(k)) and
            normalizar(atual.get(k))!=normalizar(novo.get(k)) for k in ('cidade','uf'))
        if conflito_municipio and not identidade:
            if metros>60:continue
            encontrados.append({'estado':'pendente','motivo':'municipio_divergente','id':atual.get('id'),
                'mapbox_id':atual.get('mapbox_id'),'nome':atual['nome'],'distancia_m':round(metros,2)})
            continue
        a,b=tokens(novo['nome']),tokens(atual['nome'])
        comuns=a&b
        endereco=rua_numero(novo.get('endereco'))
        mesmo_endereco=bool(endereco and endereco==rua_numero(atual.get('endereco')))
        mesmo_nome=bool(a and a==b)
        similar=bool(len(comuns)>=2 and (a<=b or b<=a or SequenceMatcher(None,' '.join(sorted(a)),' '.join(sorted(b))).ratio()>=.75))
        motivo=None; estado='duplicado'
        if identidade: motivo='mesmo_identificador'
        elif mesmo_endereco and metros<=150: motivo='mesmo_logradouro_numero'
        elif mesmo_endereco: motivo='endereco_com_coordenadas_divergentes';estado='pendente'
        elif metros<=150 and ((mesmo_nome and len(a)>=2) or similar): motivo='nome_e_localizacao'
        elif metros<=30 and len(comuns)>=2: motivo='nome_e_proximidade'
        elif metros<=60 or (metros<=2000 and (mesmo_nome or similar)):
            motivo='identidade_fisica_ambigua';estado='pendente'
        if motivo:
            destino=identificadores if identidade else encontrados
            destino.append({'estado':estado,'motivo':motivo,'id':atual.get('id'),
                'mapbox_id':atual.get('mapbox_id'),'nome':atual['nome'],'distancia_m':round(metros,2)})
    return identificadores or encontrados


def endereco_catalogo(bruto):
    partes=re.split(r',\s*Jo[aã]o\s+Pessoa\s*-\s*(?:PB|Para[ií]ba)',str(bruto),maxsplit=1,flags=re.I)
    if len(partes)!=2: raise ValueError('Endereço não confirma João Pessoa/PB.')
    inicio=partes[0].strip()
    split=inicio.rsplit(' - ',1) if ' - ' in inicio else inicio.rsplit(',',1)
    if len(split)!=2 or not all(s.strip() for s in split): raise ValueError('Bairro não informado.')
    return split[0].strip(),split[1].strip()


HORARIOS={normalizar(original):curto for original,curto in (
    ('Segunda a Sexta 08:00 às 18:00\nSábado 08:00 às 13:00\nDomingo fechado','Seg-sex 08h-18h; sáb 08h-13h; dom fechado'),
    ('Segunda a Sábado - 07:00 às 22:00\nDomingo - 07:00 às 20:00','Seg-sáb 07h-22h; dom 07h-20h'),
    ('De Segunda a Sexta 08:00 as 18:00h\nAos Sábados 08:00 as 12:00h','Seg-sex 08h-18h; sáb 08h-12h'),
    ('Segunda a Sexta, das 08:00 às 18:00, e aos sábados, das 08:00 à 13:00 horas.','Seg-sex 08h-18h; sáb 08h-13h'),
    ('07:00 até às 22:00 de segunda feira à sexta feira; 07:00 até às 13:00 aos sábados.','Seg-sex 07h-22h; sáb 07h-13h'),
)}


def preparar_identidade(captura):
    if captura.get('status')!='ok': raise ValueError('Fonte indisponível.')
    if captura.get('validacao_externa',{}).get('estado')=='divergente':
        raise ValueError('Endereço diverge de fonte oficial: não cadastrar sem localização consistente.')
    d=captura['dados']
    lat,lng=d.get('latitude'),d.get('longitude')
    if type(lat) not in (int,float) or type(lng) not in (int,float) or not (-7.29<=lat<=-7.02 and -35<=lng<=-34.78):
        raise ValueError('Coordenadas não confirmam a área de João Pessoa.')
    endereco,bairro=endereco_catalogo(d.get('address'))
    if not re.search(r'[a-zA-ZÀ-ÿ]',endereco) or re.match(r'^(?:coordenadas|gps|-?\d+[.,]\d+)',endereco,re.I):
        raise ValueError('Logradouro não publicado; coordenadas não substituem endereço.')
    nome=d.get('name') or d.get('displayName')
    if not isinstance(nome,str) or not 1<=len(nome)<=100: raise ValueError('Nome ausente ou longo.')
    return {'mapbox_id':'manual:eletroposto:carregados_'+str(d['id']),'nome':nome,
        'endereco':endereco,'bairro':bairro,'cidade':'João Pessoa','uf':'PB','latitude':lat,'longitude':lng}


def preparar_registro(captura):
    identidade=preparar_identidade(captura);d=captura['dados']
    if 'acesso_publicado' in d and normalizar(d['acesso_publicado'])!='publico':
        raise ValueError('Acesso público não confirmado na fonte principal.')
    if d.get('isInactive') or d.get('isBlockedByAdmin') or d.get('sourceUnderRepairAt') or d.get('enabled') is not True:
        raise ValueError('Estação indisponível ou em manutenção na fonte.')
    complemento={}
    if captura.get('fonte_complementar'):
        from services.fontes_eletropostos import combinar
        complemento=combinar(captura,captura['fonte_complementar'])
    if captura.get('fonte_adicional'):
        from services.fontes_rotas import combinar_rotas
        complemento=combinar_rotas(captura,captura['fonte_adicional'],complemento)
    extras=complemento.get('campos',{})
    horario=d.get('hours') or extras.get('horario')
    if not horario or normalizar(horario) in ('9','a combinar') or normalizar(horario).startswith('ate as'):
        raise ValueError('Horário completo não informado.')
    horario=HORARIOS.get(normalizar(horario),'; '.join(str(horario).splitlines()))
    if len(horario)>50: raise ValueError('Horário precisa de revisão de abreviação.')
    tarifa=d.get('priceKwh') if d.get('priceKwh') is not None else extras.get('tarifa')
    if type(tarifa) not in (int,float) or not math.isfinite(tarifa) or not 0<=tarifa<=25:
        raise ValueError('Tarifa por kWh não informada.')
    carregadores=d.get('stations') or []
    conectores=[o for s in carregadores for o in s.get('outlets',[]) if o.get('connectorName') or o.get('connector')]
    potencias=[s.get('killowatts') for s in carregadores]+[o.get('kilowatts') for o in conectores]+[d.get('maxReportedPower'),extras.get('potencia_kw')]
    if not conectores or not any(type(p) in (int,float) and math.isfinite(p) and p>0 for p in potencias):
        raise ValueError('Conector ou potência não informado.')
    rede=d.get('rede_publicada')
    return {**identidade,'horario_funcionamento':horario,'tipo_posto':'Eletroposto',
        'marca':rede if rede and normalizar(rede) not in ('outro','outros') else None,'marca_origem':'manual',
        'oferta':{'combustivel_codigo':'recarga_eletrica','disponivel_manual':1,'disponivel_osm':None},
        'referencia_kwh':None,**({'proveniencia_complementar':complemento} if complemento else {})}  # Tarifa externa não vira preço observado.
