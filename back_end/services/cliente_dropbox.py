"""Autenticação compartilhada: prefere OAuth renovável e mantém token legado."""
import os


class ConfiguracaoDropboxInvalida(ValueError):
    pass


def configuracao(env):
    refresh=(env.get('DROPBOX_REFRESH_TOKEN') or '').strip()
    chave=(env.get('DROPBOX_APP_KEY') or '').strip()
    segredo=(env.get('DROPBOX_APP_SECRET') or '').strip()
    if refresh or chave or segredo:
        if not refresh or not chave:
            raise ConfiguracaoDropboxInvalida('Configure DROPBOX_REFRESH_TOKEN e DROPBOX_APP_KEY juntos.')
        return {'oauth2_refresh_token':refresh,'app_key':chave,**({'app_secret':segredo} if segredo else {})}
    token=(env.get('DROPBOX_TOKEN') or '').strip()
    if not token: raise ConfiguracaoDropboxInvalida('Autenticação Dropbox não configurada.')
    return {'oauth2_access_token':token}


def disponivel(env):
    try: configuracao(env); return True
    except ConfiguracaoDropboxInvalida: return False


def criar_cliente(env=None,**opcoes):
    import dropbox
    auth=configuracao(os.environ if env is None else env)
    return dropbox.Dropbox(**auth,**{'timeout':15,**opcoes})
