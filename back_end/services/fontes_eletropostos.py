"""Complementos públicos por JSON-LD, com identidade e proveniência por campo."""
from datetime import datetime,timedelta,timezone
import math,re
from urllib.parse import urlsplit
from services.deduplicacao_eletropostos import distancia,normalizar,tokens,preparar_identidade,rua_numero

DIAS=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')
CURTOS=('seg','ter','qua','qui','sex','sáb','dom')
REDES={'ative','charge','sinapse','solar','vapt','tupinamba','tupi','tcharge','zon','joy','energy'}


def horario_publicado(texto,especificacoes):
    n=normalizar(texto)
    if n in {'24h','24hrs','24 horas','24h todos os dias','24 horas todos os dias',
             'aberto 24 horas','aberto 24h todos os dias','open 24 7','24 7'}:return '24h'
    partes=[];vistos=set()
    for spec in especificacoes or []:
        if not isinstance(spec,dict):raise ValueError('Horário estruturado inválido.')
        dias=spec.get('dayOfWeek',[])
        if not isinstance(dias,list):raise ValueError('Dias não publicados de forma explícita.')
        dias=[d.rsplit('/',1)[-1] if isinstance(d,str) else '' for d in dias]
        if not dias or any(d not in DIAS or d in vistos for d in dias):raise ValueError('Dias ausentes ou conflitantes.')
        vistos.update(dias)
        inicio,fim=spec.get('opens'),spec.get('closes')
        for v in (inicio,fim):
            if not isinstance(v,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d|24:00',v):
                raise ValueError('Horário sem início e fim válidos.')
        if inicio==fim:raise ValueError('Horário sem intervalo inequívoco.')
        indices=sorted(DIAS.index(d) for d in dias)
        if indices==list(range(7)):rotulo='Diário'
        elif indices==list(range(indices[0],indices[-1]+1)):
            rotulo=CURTOS[indices[0]]+('-'+CURTOS[indices[-1]] if len(indices)>1 else '')
        else:rotulo=','.join(CURTOS[i] for i in indices)
        def curto(v):return v[:2]+'h'+(v[3:] if v[3:]!='00' else '')
        partes.append(rotulo+' '+curto(inicio)+'-'+curto(fim))
    resultado='; '.join(partes)
    if not resultado or len(resultado)>50:raise ValueError('Horário completo não publicado ou extenso.')
    return resultado


def ler_vatts(captura,agora=None):
    u=urlsplit(captura.get('url',''))
    if (u.scheme!='https' or u.netloc!='vatts.com.br' or u.query or u.fragment or
        not re.fullmatch(r'/eletropostos/pb/joao-pessoa/[^/]+/?',u.path)):
        raise ValueError('URL complementar não permitida.')
    if captura.get('status')!='ok' or captura.get('http')!=200 or not re.fullmatch(r'[0-9a-f]{64}',captura.get('html_sha256','')):
        raise ValueError('Fonte complementar não conferida.')
    data=datetime.fromisoformat(captura['consultado_em_utc']);agora=agora or datetime.now(timezone.utc)
    if data.tzinfo is None or not agora-timedelta(hours=48)<=data<=agora+timedelta(minutes=5):
        raise ValueError('Fonte complementar expirada.')
    objetos=[d for d in captura.get('ld',[]) if isinstance(d,dict) and d.get('@type')=='LocalBusiness']
    if len(objetos)!=1:raise ValueError('Identidade complementar não é única.')
    d=objetos[0];g=d.get('geo',{});a=d.get('address',{})
    if normalizar(a.get('addressLocality'))!='joao pessoa' or a.get('addressRegion')!='PB' or a.get('addressCountry')!='BR':
        raise ValueError('Município complementar divergente.')
    lat,lon=g.get('latitude'),g.get('longitude')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (lat,lon)) or not(-7.29<=lat<=-7.02 and -35<=lon<=-34.78):
        raise ValueError('Coordenadas complementares inválidas.')
    if not isinstance(d.get('name'),str) or not 1<=len(d['name'])<=150:raise ValueError('Nome complementar inválido.')
    if d.get('publicAccess') is not True:raise ValueError('Acesso público complementar não confirmado.')
    textos=[t[len('Horário informado: '):].rstrip('.') for t in captura.get('textos',[]) if isinstance(t,str) and t.startswith('Horário informado: ')]
    textos=list(dict.fromkeys(textos))
    horario=None
    if len(textos)==1:
        try:horario=horario_publicado(textos[0],d.get('openingHoursSpecification'))
        except ValueError:pass
    precos=[p.get('value') for p in d.get('additionalProperty',[]) if p.get('name')=='Preço do kWh' and p.get('unitText')=='BRL/kWh']
    tarifa=None
    if len(precos)==1 and type(precos[0]) in (int,float) and math.isfinite(precos[0]) and 0<=precos[0]<=25:tarifa=precos[0]
    conectores=[];potencias=[]
    for item in d.get('amenityFeature',[]):
        nome=item.get('name','')
        if item.get('value') is True and isinstance(nome,str) and nome.startswith('Conector ') and len(nome)<=150:
            conectores.append(nome.removeprefix('Conector '))
            for p in re.findall(r'\b(\d+(?:[.,]\d+)?)\s*kW\b',nome,re.I):
                valor=float(p.replace(',','.'))
                if 0<valor<=2000:potencias.append(valor)
    return {'nome':d['name'],'endereco':a.get('streetAddress'),'cidade':'João Pessoa','uf':'PB',
        'latitude':lat,'longitude':lon,'horario':horario,'tarifa':tarifa,
        'potencia_kw':max(potencias) if potencias else None,'conectores':conectores,
        'url':captura['url'],'html_sha256':captura['html_sha256'],'consultado_em_utc':captura['consultado_em_utc']}


def combinar(principal,complementar,agora=None):
    return combinar_campos(principal,ler_vatts(complementar,agora))


def combinar_campos(principal,v):
    """Concilia valores publicados sem escolher uma tarifa conflitante."""
    identidade=preparar_identidade(principal)
    a,b=tokens(identidade['nome']),tokens(v['nome']);comuns=a&b
    nome_igual=normalizar(identidade['nome'])==normalizar(v['nome'])
    compativel=(nome_igual or (len(comuns)>=2 and (a<=b or b<=a))) and bool(comuns-REDES)
    metros=distancia(identidade,v)
    if metros>60 or not compativel:raise ValueError('Identidade física complementar não confirmada.')
    secundario=str(v['endereco'] or '')
    if re.match(r'^(?:coordenadas|gps|-?\d+[.,]\d+)',secundario,re.I):secundario=''
    else:
        secundario=re.split(r',?\s*Jo[aã]o\s+Pessoa(?:\s*[-/]\s*|\s+)(?:PB|Para[ií]ba)\b',secundario,maxsplit=1,flags=re.I)[0]
        secundario=secundario.split(' - ',1)[0]
        secundario=re.sub(r'\b\d{5}-\d{3}\b','',secundario)
    ea,eb=rua_numero(identidade['endereco']),rua_numero(secundario)
    if ea and eb and ea!=eb:
        # A omissão do tipo do logradouro não muda nome e número publicados.
        def sem_tipo(e):return re.sub(r'^(?:r|av)\s+','',e[0]),e[1]
        tipos=[e[0].split()[0] in ('r','av') for e in (ea,eb)]
        if tipos[0]==tipos[1] or sem_tipo(ea)!=sem_tipo(eb):raise ValueError('Endereços das fontes divergentes.')
    d=principal['dados']
    if type(d.get('priceKwh')) in (int,float) and v['tarifa'] is not None and abs(d['priceKwh']-v['tarifa'])>.0001:
        raise ValueError('Tarifas publicadas divergentes.')
    campos={}
    if not d.get('hours') and v['horario']:campos['horario']=v['horario']
    if d.get('priceKwh') is None and v['tarifa'] is not None:campos['tarifa']=v['tarifa']
    potencias=[s.get('killowatts') for s in d.get('stations',[])]+[d.get('maxReportedPower')]
    potencias += [o.get('kilowatts') for s in d.get('stations',[]) for o in s.get('outlets',[])]
    if not any(type(p) in (int,float) and math.isfinite(p) and p>0 for p in potencias) and v['potencia_kw']:
        campos['potencia_kw']=v['potencia_kw']
    if not campos:raise ValueError('Sem campo ausente que possa ser complementado.')
    return {'campos':campos,'distancia_m':round(metros,2),'fonte':{k:v[k] for k in
        ('url','html_sha256','consultado_em_utc','nome','endereco','latitude','longitude')},
        'fonte_principal_sha256':principal['html_sha256']}
