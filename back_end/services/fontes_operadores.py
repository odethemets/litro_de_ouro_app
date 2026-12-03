"""Horários e endereços do mapa público do operador, com origem por campo."""
from datetime import date,datetime,timedelta,timezone
import math,re
from urllib.parse import urlsplit
from services.deduplicacao_eletropostos import distancia,normalizar,tokens

CAMINHO='/wp-content/themes/vapt/assets/data/stations.json'
GENERICOS={'vapt','academia','pet','shop','auto','center','body','portal','sol','24h','car','grupo','colegio','curso'}


def ler_vapt(fonte,agora=None):
    agora=agora or datetime.now(timezone.utc)
    u=urlsplit(fonte.get('url',''))
    if u.scheme!='https' or u.netloc!='vaptrecarga.com.br' or u.path!=CAMINHO or u.fragment or (u.query and not re.fullmatch(r'v=\d+',u.query)):
        raise ValueError('URL do operador não permitida.')
    if fonte.get('http')!=200 or not re.fullmatch(r'[0-9a-f]{64}',fonte.get('html_sha256','')):
        raise ValueError('Captura do operador não conferida.')
    consulta=datetime.fromisoformat(fonte['consultado_em_utc'])
    geracao=date.fromisoformat(fonte['gerado_em'])
    if consulta.tzinfo is None or not agora-timedelta(hours=48)<=consulta<=agora+timedelta(minutes=5):
        raise ValueError('Captura do operador expirada.')
    if not agora.date()-timedelta(days=30)<=geracao<=agora.date():
        raise ValueError('Data de geração do operador fora do limite.')
    s=fonte['estacao']
    if not isinstance(s.get('id'),str) or not re.fullmatch(r'pb-joao-pessoa-[a-z0-9-]+',s['id']):
        raise ValueError('Identificador do operador inválido.')
    if s.get('city')!='João Pessoa' or s.get('uf')!='PB':raise ValueError('Município do operador divergente.')
    if not isinstance(s.get('place'),str) or not 1<=len(s['place'])<=150:raise ValueError('Nome do operador inválido.')
    lat,lon=s.get('lat'),s.get('lng')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (lat,lon)) or not(-7.29<=lat<=-7.02 and -35<=lon<=-34.78):
        raise ValueError('Coordenadas do operador inválidas.')
    # O endereço publicado contém bairro e município; não acrescenta CEP ou país.
    endereco=s.get('address','').replace(' — ',' - ').replace(' – ',' - ')
    if not re.fullmatch(r'.+ - .+, João Pessoa - PB',endereco):raise ValueError('Endereço do operador incompleto.')
    horario=s.get('hours')
    if s.get('open_24h') is True and normalizar(horario)=='aberto 24h':curto='24h'
    elif s.get('open_24h') is False:
        m=re.fullmatch(r'Todos os dias, ([0-2]\d:[0-5]\d)[–-]([0-2]\d:[0-5]\d)',str(horario))
        if not m or any(int(x[:2])>23 for x in m.groups()) or m[1]==m[2]:raise ValueError('Horário do operador não interpretado.')
        curto='Diário '+m[1]+'-'+m[2]
    else:raise ValueError('Horário do operador conflitante ou ausente.')
    return {'nome':s['place'],'endereco':endereco,'latitude':lat,'longitude':lon,'horario':curto,'estacao':s}


def projetar(captura,fonte,agora=None):
    """Prioridade explícita do operador para endereço/horário de um vínculo seguro."""
    v=ler_vapt(fonte,agora);d=captura['dados']
    a,b=tokens(d.get('name')),tokens(v['nome']);comuns=(a&b)-GENERICOS
    metros=distancia(d,v)
    rede=normalizar(d.get('rede_publicada'))
    if not comuns or metros>60 or (rede and rede!='vapt'):
        raise ValueError('Identidade física do operador não confirmada.')
    if d.get('hours') and normalizar(d['hours']) not in ('24h','aberto 24h todos os dias','aberto 24h'):
        raise ValueError('Horário principal existente exige conciliação.')
    if d.get('hours') and v['horario']!='24h':raise ValueError('Horários das fontes divergentes.')
    campos={'address':v['endereco'],'hours':v['horario']}
    copia={**d,**campos}
    prova={k:fonte[k] for k in ('url','html_sha256','consultado_em_utc','gerado_em')}
    prova.update(id_operador=v['estacao']['id'],estacao_publicada=v['estacao'],distancia_m=round(metros,2),
        campos_aplicados=campos,valores_principais_preservados={k:d.get(k) for k in campos},
        regra='Endereço e horário publicados pelo operador; identidade por nome distintivo e posição até 60 m. Sem atualização automática de cadastro existente.')
    return {**captura,'dados':copia,'dados_originais':d,'proveniencia_operador':prova}
