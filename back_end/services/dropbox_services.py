import os
import dropbox
import uuid
from services.cliente_dropbox import criar_cliente, disponivel

def upload_foto_totem(file_stream, filename):
    if not disponivel(os.environ):
        print("Aviso: autenticação Dropbox não configurada")
        return None

    try:
        # Liga ao Dropbox
        dbx = criar_cliente()
        
        # Gera um nome único para a imagem não sobrescrever outras
        extensao = filename.split('.')[-1]
        nome_unico = f"totem_{uuid.uuid4().hex}.{extensao}"
        caminho_dropbox = f"/litro_de_ouro_totens/{nome_unico}"

        # Faz o Upload
        dbx.files_upload(file_stream.read(), caminho_dropbox)
        
        # Cria o link de visualização da prova
        resposta = dbx.sharing_create_shared_link(caminho_dropbox)
        if resposta is None or not isinstance(resposta.url, str):
            return None
        link = resposta.url
        
        # Troca 'dl=0' por 'raw=1' para renderizar direto na web se precisarmos
        link_direto = link.replace("?dl=0", "?raw=1")
        
        return link_direto
    except Exception as e:
        print(f"Erro no Dropbox: {type(e).__name__}")
        return None
