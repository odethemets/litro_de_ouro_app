"""Backup consistente de todo o schema; restauração apenas em Docker local descartável."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dotenv import dotenv_values
from services.database import config_from_mapping, get_db_connection, DatabaseConfig
from services.contrato_migracoes import load_migrations, split_sql
from services.migrations import run
from services.transferencia_banco import digest, q

PASTA=ROOT/'backups/ensaio-20261202'
NOME='ldo-restauracao-20261202'


def cli(args,**kwargs):
    proc=subprocess.run(['docker',*args],capture_output=True,**kwargs)
    if proc.returncode: raise RuntimeError('FalhaDocker:'+str(args[0]))
    return proc.stdout+proc.stderr if args[0]=='logs' else proc.stdout


def certificados():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    pasta=PASTA/'certs'; pasta.mkdir(parents=True,exist_ok=True)
    chave=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    nome=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Litro de Ouro ensaio local')])
    agora=datetime.now(timezone.utc)
    ca=x509.CertificateBuilder().subject_name(nome).issuer_name(nome).public_key(chave.public_key()).serial_number(x509.random_serial_number()).not_valid_before(agora-timedelta(minutes=5)).not_valid_after(agora+timedelta(days=2)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).add_extension(x509.KeyUsage(digital_signature=True,key_encipherment=False,content_commitment=False,data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=False,decipher_only=False),critical=True).add_extension(x509.SubjectKeyIdentifier.from_public_key(chave.public_key()),critical=False).sign(chave,hashes.SHA256())
    server_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    server=x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'localhost')])).issuer_name(nome).public_key(server_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(agora-timedelta(minutes=5)).not_valid_after(agora+timedelta(days=2)).add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost'),x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(chave.public_key()),critical=False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(chave,hashes.SHA256())
    (pasta/'ca.pem').write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    (pasta/'server.pem').write_bytes(server.public_bytes(serialization.Encoding.PEM))
    (pasta/'server-key.pem').write_bytes(server_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    return pasta


def capturar():
    cfg=config_from_mapping({k:v for k,v in dotenv_values(ROOT/'.env.tidb',interpolate=False).items() if v is not None})
    if cfg.database!='litro_de_ouro': raise ValueError('Destino da captura recusado.')
    conn=get_db_connection(config=cfg,read_only=True)
    resultado={}; backup=PASTA/'tidb_completo.sql'
    try:
        with conn.cursor() as cursor, backup.open('x',encoding='utf-8',newline='\n') as arq:
            cursor.execute('SELECT DATABASE() AS banco,VERSION() AS versao')
            ident=cursor.fetchone()
            if not ident or ident['banco']!='litro_de_ouro' or 'tidb' not in ident['versao'].lower(): raise ValueError('Origem recusada.')
            cursor.execute("SELECT TABLE_NAME AS nome FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
            tabelas=[r['nome'] for r in cursor.fetchall()]
            arq.write('-- Backup privado: contém dados de contas. Não publicar.\nSET NAMES utf8mb4;\nSET time_zone=\'+00:00\';\nSET FOREIGN_KEY_CHECKS=0;\n')
            for tabela in tabelas:
                cursor.execute('SHOW CREATE TABLE '+q(tabela)); row=cursor.fetchone()
                if row is None: raise ValueError('DDL da captura ausente.')
                ddl=next(v for k,v in row.items() if k.lower()=='create table')
                cursor.execute('SELECT * FROM '+q(tabela))
                dados=list(cursor.fetchall()); colunas=[c[0] for c in cursor.description]
                if len(dados)>100000: raise ValueError('Tabela acima do limite de captura.')
                # Ordenação canônica independe do plano físico de leitura do servidor.
                dados.sort(key=lambda r:json.dumps([str(r[c]) for c in colunas],ensure_ascii=False))
                resultado[tabela]={'linhas':len(dados),'colunas':colunas,'sha256':digest(dados,colunas)}
                arq.write(ddl+';\n')
                sql='INSERT INTO '+q(tabela)+' ('+','.join(q(c) for c in colunas)+') VALUES ('+','.join(['%s']*len(colunas))+')'
                for row in dados: arq.write(cursor.mogrify(sql,tuple(row[c] for c in colunas))+';\n')
            arq.write('SET FOREIGN_KEY_CHECKS=1;\n'); arq.flush(); os.fsync(arq.fileno())
        conn.rollback()
        return resultado,hashlib.sha256(backup.read_bytes()).hexdigest()
    finally: conn.close()


def exercitar(cfg):
    from flask import Flask
    import jwt
    from unittest.mock import patch
    from app.rotas import precos,conta
    from services import politica_precos
    segredo=secrets.token_hex(32)
    app=Flask('ensaio-mysql-local');app.config.update(SECRET_KEY=segredo,TESTING=True)
    app.register_blueprint(precos.precos_bp,url_prefix='/precos');app.register_blueprint(conta.conta_bp,url_prefix='/conta')
    conn=get_db_connection(config=cfg)
    from werkzeug.security import generate_password_hash
    with conn.cursor() as c:
        c.execute("INSERT INTO usuarios(nome,email,senha,email_verificado,karma) VALUES('Ensaio sintético',%s,%s,1,0)",('ensaio-'+secrets.token_hex(8)+'@example.invalid',generate_password_hash('somente-ensaio-local')))
        usuario=c.lastrowid
        c.execute("INSERT INTO postos(nome,latitude,longitude,tipo_posto) VALUES('[ENSAIO LOCAL]',-7.11,-34.86,'Convencional')")
        posto=c.lastrowid
    conn.commit()
    token=jwt.encode({'usuario_id':usuario,'ver':0,'exp':datetime.now(timezone.utc)+timedelta(minutes=10)},segredo,algorithm='HS256')
    headers={'Authorization':'Bearer '+token,'Idempotency-Key':secrets.token_hex(16)}
    dados={'posto_id':posto,'latitude':-7.11,'longitude':-34.86,'precisao_m':10,'simulada':False,
        'itens':[{'tipo_combustivel':'Gasolina Comum','preco':'6.19'}]}
    def conectar(**opcoes): return get_db_connection(config=cfg,**opcoes)
    def enviar(_):
        with app.test_client() as client:
            r=client.post('/precos/lote',json=dados,headers=headers)
            return r.status_code,r.get_json()
    with patch.object(precos,'get_db_connection',side_effect=conectar),patch('app.utils.decorator.get_db_connection',side_effect=conectar),patch.dict(os.environ,{'IDEMPOTENCIA_PRECOS_ATIVA':'true'}):
        with ThreadPoolExecutor(max_workers=2) as pool: respostas=list(pool.map(enviar,range(2)))
        if any(s!=201 for s,_ in respostas) or respostas[0][1]!=respostas[1][1]: raise AssertionError('Repetições concorrentes divergentes.')
        with app.test_client() as client:
            consulta=client.get('/precos/pedidos/'+headers['Idempotency-Key'],headers=headers)
            if consulta.status_code!=200: raise AssertionError('Consulta de recibo falhou.')
    conn.rollback()
    with conn.cursor() as c:
        for tabela,where in (('registos_preco','usuario_id'),('historico_karma','usuario_id'),('pedidos_preco','usuario_id')):
            c.execute('SELECT COUNT(*) AS n FROM '+q(tabela)+' WHERE '+where+'=%s',(usuario,))
            quantidade=c.fetchone()
            if not quantidade or quantidade['n']!=1: raise AssertionError('Duplicação de efeitos em '+tabela)
        c.execute('SELECT karma FROM usuarios WHERE id=%s',(usuario,))
        saldo=c.fetchone()
        if not saldo or saldo['karma']!=5: raise AssertionError('Karma duplicado.')
    conn.rollback();conn.close()
    return {'repeticoes_concorrentes':2,'precos_criados':1,'recibos':1,'karma':5,'consulta_recibo':200}


def main():
    PASTA.mkdir(parents=True,exist_ok=True)
    resumo={'status':'iniciado','dados_reais_modificados':False}
    criado=False
    try:
        resumo['etapa']='capturar_backup'
        if (PASTA/'captura.json').exists():
            salvo=json.loads((PASTA/'captura.json').read_text(encoding='utf-8'));meta=salvo['tabelas'];sha=salvo['sha256']
            if hashlib.sha256((PASTA/'tidb_completo.sql').read_bytes()).hexdigest()!=sha: raise ValueError('Backup alterado.')
        else:
            meta,sha=capturar()
            (PASTA/'captura.json').write_text(json.dumps({'tabelas':meta,'sha256':sha},ensure_ascii=False,indent=2),encoding='utf-8')
        resumo.update(backup_sha256=sha,tabelas=meta)
        print(json.dumps({'etapa':'backup_confirmado','tabelas':len(meta),'linhas':sum(m['linhas'] for m in meta.values()),'sha256':sha}),flush=True)
        resumo['etapa']='iniciar_mysql'
        pasta=certificados(); senha=secrets.token_hex(24)
        cli(['run','--detach','--rm','--name',NOME,'-p','127.0.0.1:18306:3306','-e','MYSQL_ROOT_PASSWORD='+senha,
            '-e','MYSQL_ROOT_HOST=%','-e','MYSQL_DATABASE=litro_de_ouro','--mount','type=bind,source='+str(pasta)+',target=/certs,readonly',
            'mysql:8.4','--ssl-ca=/certs/ca.pem','--ssl-cert=/certs/server.pem','--ssl-key=/certs/server-key.pem','--require-secure-transport=ON'])
        criado=True
        cfg=DatabaseConfig('127.0.0.1',18306,'root',senha,'litro_de_ouro',str(pasta/'ca.pem'))
        conn=None
        for _ in range(45):
            try: conn=get_db_connection(config=cfg);break
            except Exception as erro:
                from scripts.migrar_banco import diagnostico_erro
                resumo['ultima_falha_local']=diagnostico_erro(erro,'conectar_local')
                time.sleep(1)
        if conn is None:
            logs=cli(['logs',NOME]).decode('utf-8',errors='replace')
            resumo['diagnostico_mysql']=[l for l in logs.splitlines()[-15:] if not any(p in l.lower() for p in ('password','token','secret'))]
            raise RuntimeError('MySQLLocalIndisponivel')
        resumo['etapa']='restaurar'
        with conn.cursor() as c:
            for sql in split_sql((PASTA/'tidb_completo.sql').read_text(encoding='utf-8')): c.execute(sql)
        conn.commit()
        for tabela,esperado in meta.items():
            with conn.cursor() as c: c.execute('SELECT * FROM '+q(tabela));dados=list(c.fetchall())
            dados.sort(key=lambda r:json.dumps([str(r[c]) for c in esperado['colunas']],ensure_ascii=False))
            if len(dados)!=esperado['linhas'] or digest(dados,esperado['colunas'])!=esperado['sha256']: raise AssertionError('Restauração divergente: '+tabela)
        conn.rollback();resumo['restauracao_integral']='conferida_por_contagem_e_hash'
        resumo['etapa']='migrar_local'
        rel=run(conn,load_migrations(ROOT/'migrations'),apply=True,expected_database='litro_de_ouro')
        resumo['migracoes_locais']=rel['aplicadas_nesta_execucao'];conn.close()
        resumo['etapa']='concorrencia'
        resumo['idempotencia_mysql']=exercitar(cfg)
        resumo['status']='ok'
    except Exception as erro:
        resumo.update(status='falha',erro_tipo=type(erro).__name__)
        import traceback
        resumo['erro_pontos']=[{'funcao':f.name,'linha':f.lineno} for f in traceback.extract_tb(erro.__traceback__)[-4:]]
        # Texto de erro pode conter SQL/dados privados: não é emitido.
    finally:
        if criado:
            cli(['stop',NOME]);resumo['container_descartado']=True
        saida=ROOT/'relatorios/finalizacao-automatica-20261202/restauracao.json';saida.parent.mkdir(parents=True,exist_ok=True)
        saida.write_text(json.dumps(resumo,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in resumo.items() if k!='tabelas'},ensure_ascii=False))
    return 0 if resumo['status']=='ok' else 2


if __name__=='__main__': raise SystemExit(main())
