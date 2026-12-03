import unittest
from unittest.mock import patch
from services.cliente_dropbox import criar_cliente,disponivel,ConfiguracaoDropboxInvalida


class ClienteDropboxTests(unittest.TestCase):
    def test_refresh_pkce_prevalece_sobre_token_antigo(self):
        with patch('dropbox.Dropbox') as cliente:
            criar_cliente({'DROPBOX_TOKEN':'expirado-sintetico','DROPBOX_REFRESH_TOKEN':'refresh-sintetico','DROPBOX_APP_KEY':'chave-sintetica'})
        self.assertEqual(cliente.call_args.kwargs,{'oauth2_refresh_token':'refresh-sintetico','app_key':'chave-sintetica','timeout':15})
    def test_refresh_confidencial_usa_secret_e_limites_explicitos(self):
        with patch('dropbox.Dropbox') as cliente:
            criar_cliente({'DROPBOX_REFRESH_TOKEN':'r','DROPBOX_APP_KEY':'k','DROPBOX_APP_SECRET':'s'},max_retries_on_error=1)
        self.assertEqual(cliente.call_args.kwargs['app_secret'],'s')
        self.assertEqual(cliente.call_args.kwargs['max_retries_on_error'],1)
    def test_token_legado_continua_suportado(self):
        with patch('dropbox.Dropbox') as cliente: criar_cliente({'DROPBOX_TOKEN':'legado-sintetico'})
        self.assertEqual(cliente.call_args.kwargs,{'oauth2_access_token':'legado-sintetico','timeout':15})
    def test_refresh_parcial_nao_cai_silenciosamente_em_token_expirado(self):
        env={'DROPBOX_TOKEN':'legado','DROPBOX_APP_KEY':'sem-refresh'}
        self.assertFalse(disponivel(env))
        with patch('dropbox.Dropbox') as cliente,self.assertRaises(ConfiguracaoDropboxInvalida):criar_cliente(env)
        self.assertFalse(cliente.called)
    def test_erro_de_configuracao_nao_expoe_valores(self):
        with self.assertRaises(ConfiguracaoDropboxInvalida) as erro:criar_cliente({'DROPBOX_REFRESH_TOKEN':'segredo-privado-sintetico'})
        self.assertNotIn('segredo-privado',str(erro.exception))


if __name__=='__main__':unittest.main()
