import os
import dropbox
import uuid
from services.cliente_dropbox import criar_cliente, disponivel
from services.links_dropbox import url_imagem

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
        
        # Links modernos incluem rlkey antes de dl; trata a query por parâmetro.
        link_direto = url_imagem(link)
        
        return link_direto
    except Exception as e:
        print(f"Erro no Dropbox: {type(e).__name__}")
        return None
