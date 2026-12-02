"""Confere origem e conteúdo de uma captura OSM arquivada; não acessa banco."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.operacao_osm import api_github
from services.validacao_fonte_osm import validar_fonte, rejeitar_constante


class FonteArquivadaInvalida(ValueError):
    """Somente mensagens controladas, sem conteúdo privado de requisições."""


def referencia(env):
    run = env.get("OSM_FONTE_RUN_ID", "")
    artefato = env.get("OSM_FONTE_ARTEFATO_ID", "")
    sha = env.get("OSM_FONTE_SHA256", "")
    if any(not isinstance(v, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", v)
           for v in (run, artefato)):
        raise FonteArquivadaInvalida("informe_run_e_artefato_validos")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
        raise FonteArquivadaInvalida("informe_sha256_da_fonte_revisada")
    return run, artefato, sha.lower()


def conferir_origem(env, consultar=api_github):
    run, artefato, sha = referencia(env)
    repo = env.get("GITHUB_REPOSITORY", "")
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise FonteArquivadaInvalida("repositorio_invalido")
    meta = consultar(env, "/actions/artifacts/" + artefato)
    if not isinstance(meta, dict):
        raise FonteArquivadaInvalida("metadados_artefato_invalidos")
    nome = meta.get("name")
    tentativa = re.fullmatch(r"osm-fonte-" + run + r"-([1-9][0-9]*)", nome) if isinstance(nome, str) else None
    origem = meta.get("workflow_run")
    tamanho = meta.get("size_in_bytes")
    if (meta.get("id") != int(artefato) or meta.get("expired") is not False
            or type(tamanho) is not int or not 0 < tamanho <= 32 * 1024 * 1024
            or tentativa is None or not isinstance(origem, dict)
            or origem.get("id") != int(run)):
        raise FonteArquivadaInvalida("artefato_nao_corresponde_a_captura")
    # Uma nova tentativa do mesmo run não muda a evidência da tentativa arquivada.
    execucao = consultar(env, "/actions/runs/" + run + "/attempts/" + tentativa[1])
    if not isinstance(execucao, dict):
        raise FonteArquivadaInvalida("metadados_execucao_invalidos")
    repos = tuple(r.get("full_name") if isinstance(r, dict) else r
                  for r in (execucao.get("repository"), execucao.get("head_repository")))
    if (execucao.get("id") != int(run) or execucao.get("status") != "completed"
            or execucao.get("conclusion") != "success"
            or execucao.get("head_branch") != "main"
            or execucao.get("run_attempt") != int(tentativa[1])
            or any(r != repo for r in repos)
            or not isinstance(execucao.get("head_sha"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", execucao["head_sha"])
            or origem.get("head_sha") != execucao["head_sha"]):
        raise FonteArquivadaInvalida("origem_deve_ser_main_do_mesmo_repositorio_com_sucesso")
    return dict(status="ok", tipo_fonte="artefato_arquivado", run_id=int(run),
                tentativa=int(tentativa[1]), artefato_id=int(artefato),
                artefato_nome=nome, commit_origem=execucao["head_sha"], sha256_fonte=sha)


def ler(arquivo, limite):
    with Path(arquivo).open("rb") as stream:
        raw = stream.read(limite + 1)
    if not raw or len(raw) > limite:
        raise FonteArquivadaInvalida("arquivo_vazio_ou_acima_do_limite")
    return raw


def sem_chaves_repetidas(pares):
    """Recusa metadados JSON ambíguos em vez de escolher a última chave."""
    resultado = {}
    for chave, valor in pares:
        if chave in resultado:
            raise FonteArquivadaInvalida("chave_repetida_nos_metadados")
        resultado[chave] = valor
    return resultado


def conferir_manifesto(manifesto, sha):
    """Aceita os dois produtores conhecidos, exigindo concordância se coexistirem."""
    if not isinstance(manifesto, dict):
        return False
    campos = [campo for campo in ("sha256", "arquivos") if campo in manifesto]
    if not campos or ("status" in manifesto and manifesto["status"] != "ok"):
        return False
    # O produtor legado exige status; o atual publica somente o mapa arquivos.
    if "sha256" in campos and manifesto.get("status") != "ok":
        return False
    return all(isinstance(manifesto[campo], dict)
               and manifesto[campo].get("fonte.json") == sha for campo in campos)


def conferir_conteudo(arquivo, esperado, agora=None):
    if not isinstance(esperado, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", esperado):
        raise FonteArquivadaInvalida("sha256_invalido")
    arquivo = Path(arquivo)
    raw = ler(arquivo, 16 * 1024 * 1024)
    sha = hashlib.sha256(raw).hexdigest()
    if sha != esperado.lower():
        raise FonteArquivadaInvalida("bytes_divergem_da_fonte_revisada")
    resultado = validar_fonte(raw, agora=agora)
    manifesto = json.loads(ler(arquivo.parent / "manifesto.json", 128 * 1024),
                           parse_constant=rejeitar_constante,
                           object_pairs_hook=sem_chaves_repetidas)
    relatorio = json.loads(ler(arquivo.parent / "relatorio.json", 128 * 1024),
                           parse_constant=rejeitar_constante,
                           object_pairs_hook=sem_chaves_repetidas)
    if (not conferir_manifesto(manifesto, sha)
            or not isinstance(relatorio, dict) or relatorio.get("status") != "ok"
            or relatorio.get("sha256_fonte") != sha
            or relatorio.get("mysql_consultado") is not False
            or relatorio.get("gravacao_banco_habilitada") is not False):
        raise FonteArquivadaInvalida("manifesto_ou_relatorio_de_captura_incompativel")
    return dict(status="ok", tipo_fonte="artefato_arquivado", **resultado)


def main(argv=None, env=None, consultar=api_github):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fase", choices=("origem", "conteudo"), required=True)
    parser.add_argument("--saida")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env
    try:
        _, _, sha = referencia(env)
        if args.fase == "origem":
            resultado = conferir_origem(env, consultar)
            if not args.saida:
                raise FonteArquivadaInvalida("saida_da_origem_obrigatoria")
            destino = Path(args.saida)
            destino.parent.mkdir(parents=True, exist_ok=True)
            with destino.open("x", encoding="utf-8") as stream:
                json.dump(resultado, stream, ensure_ascii=False, indent=2)
        else:
            resultado = conferir_conteudo(env.get("OSM_FONTE_ARQUIVO", ""), sha)
        print(json.dumps(resultado, ensure_ascii=False))
        return 0
    except Exception as erro:
        print(json.dumps(dict(status="interrompido", fase=args.fase,
                              erro_tipo=type(erro).__name__,
                              erro_codigo=str(erro) if isinstance(erro, FonteArquivadaInvalida) else None,
                              gravacao_banco_habilitada=False), ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
