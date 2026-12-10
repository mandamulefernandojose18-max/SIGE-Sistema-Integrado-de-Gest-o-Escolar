import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano


@pytest.fixture
def utilizadores(db):
    plano = Plano.objects.create(nome='PLANO_SESSAO', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola Sessao', nif_cnpj='NIF_S', email='s@sige.mz', status='ATIVA', plano=plano)
    admin = Usuario.objects.create_user(email='admin.s@sige.mz', password='SenhaForte123', role='ADMIN_ESCOLA', escola=escola)
    return escola, admin


def _login(email='admin.s@sige.mz', senha='SenhaForte123'):
    c = APIClient()
    r = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
    assert r.status_code == 200, r.data
    return c, r.data


def _tokens(data):
    if 'refresh' in data:
        return data['access'], data['refresh']
    t = data['data']['tokens']
    return t['accessToken'], t['refreshToken']


def test_refresh_rodado_invalida_o_anterior(utilizadores):
    _, data = _login()
    _, refresh = _tokens(data)
    assert APIClient().post('/api/v1/auth/refresh/', {'refresh': refresh}, format='json').status_code == 200
    # o refresh usado fica na blacklist após a rotação
    assert APIClient().post('/api/v1/auth/refresh/', {'refresh': refresh}, format='json').status_code == 401


def test_logout_coloca_refresh_na_blacklist(utilizadores):
    _, data = _login()
    _, refresh = _tokens(data)
    assert APIClient().post('/api/v1/auth/logout/', {'refresh': refresh}, format='json').status_code == 200
    assert APIClient().post('/api/v1/auth/refresh/', {'refresh': refresh}, format='json').status_code == 401


def test_logout_e_idempotente_com_token_invalido(db):
    assert APIClient().post('/api/v1/auth/logout/', {'refresh': 'lixo'}, format='json').status_code == 200
    assert APIClient().post('/api/v1/auth/logout/', {}, format='json').status_code == 200


def test_senha_nova_exige_minimo_8(utilizadores):
    c, data = _login()
    access, _ = _tokens(data)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
    curta = c.post('/api/v1/auth/minha-senha/', {'senha_atual': 'SenhaForte123', 'nova_senha': '1234567'}, format='json')
    assert curta.status_code == 400
    ok = c.post('/api/v1/auth/minha-senha/', {'senha_atual': 'SenhaForte123', 'nova_senha': '12345678'}, format='json')
    assert ok.status_code == 200


def test_schema_openapi_exige_superadmin(utilizadores):
    assert APIClient().get('/api/schema/').status_code in (401, 403)
    c, data = _login()
    access, _ = _tokens(data)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
    assert c.get('/api/schema/').status_code == 403  # ADMIN_ESCOLA não é SUPERADMIN


@pytest.fixture(autouse=True)
def _limpar_cache():
    cache.clear()
    yield
    cache.clear()


def test_troca_de_senha_exige_senha_actual(utilizadores):
    c, data = _login()
    access, _ = _tokens(data)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
    # Sem senha actual (token roubado): recusa
    r = c.post('/api/v1/auth/minha-senha/', {'nova_senha': 'NovaSenha123'}, format='json')
    assert r.status_code == 400
    # Senha actual errada: recusa
    r = c.post('/api/v1/auth/minha-senha/', {'senha_atual': 'errada', 'nova_senha': 'NovaSenha123'}, format='json')
    assert r.status_code == 400
    # Senha actual correcta: aceita
    r = c.post('/api/v1/auth/minha-senha/', {'senha_atual': 'SenhaForte123', 'nova_senha': 'NovaSenha123'}, format='json')
    assert r.status_code == 200


def test_troca_de_senha_bloqueia_apos_varias_falhas(utilizadores):
    c, data = _login()
    access, _ = _tokens(data)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
    for _i in range(5):
        assert c.post('/api/v1/auth/minha-senha/', {'senha_atual': 'x', 'nova_senha': 'NovaSenha123'}, format='json').status_code == 400
    r = c.post('/api/v1/auth/minha-senha/', {'senha_atual': 'SenhaForte123', 'nova_senha': 'NovaSenha123'}, format='json')
    assert r.status_code == 429


def _tentar(c, senha='errada', email='admin.s@sige.mz', **extra):
    return c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json', **extra)


def test_login_bloqueia_apos_3_falhas_mesmo_com_senha_certa(utilizadores):
    c = APIClient()
    r1, r2 = _tentar(c), _tentar(c)
    assert (r1.status_code, r1.data['tentativas_restantes']) == (401, 2)
    assert (r2.status_code, r2.data['tentativas_restantes']) == (401, 1)
    r3 = _tentar(c)  # 3.ª falha: tranca logo
    assert r3.status_code == 429 and r3.data['bloqueado'] is True
    assert 'bloqueada' in r3.data['message'] and 7100 < r3.data['segundos_restantes'] <= 7200
    r = _tentar(c, 'SenhaForte123')
    assert r.status_code == 429 and r.data['bloqueado'] is True


def test_bloqueio_abre_sozinho_depois_de_2_horas_e_nao_se_prolonga(utilizadores, monkeypatch):
    from datetime import timedelta
    from django.utils import timezone
    from apps.accounts import bloqueio_login

    c = APIClient()
    for _i in range(3):
        _tentar(c)
    inicio = timezone.now()
    # Tentativas durante o bloqueio não prolongam o prazo.
    monkeypatch.setattr(bloqueio_login.timezone, 'now', lambda: inicio + timedelta(minutes=90))
    assert _tentar(c).status_code == 429
    monkeypatch.setattr(bloqueio_login.timezone, 'now', lambda: inicio + timedelta(minutes=119))
    assert _tentar(c, 'SenhaForte123').status_code == 429
    monkeypatch.setattr(bloqueio_login.timezone, 'now', lambda: inicio + timedelta(hours=2, seconds=1))
    assert _tentar(c, 'SenhaForte123').status_code == 200


def test_depois_do_bloqueio_conta_de_novo_desde_zero(utilizadores, monkeypatch):
    from datetime import timedelta
    from django.utils import timezone
    from apps.accounts import bloqueio_login

    c = APIClient()
    for _i in range(3):
        _tentar(c)
    inicio = timezone.now()
    monkeypatch.setattr(bloqueio_login.timezone, 'now', lambda: inicio + timedelta(hours=2, minutes=1))
    r = _tentar(c)
    assert r.status_code == 401 and r.data['tentativas_restantes'] == 2


def test_login_sucesso_zera_contador(utilizadores):
    c = APIClient()
    for _i in range(2):
        assert _tentar(c).status_code == 401
    assert _tentar(c, 'SenhaForte123').status_code == 200
    for _i in range(2):
        assert _tentar(c).status_code == 401
    assert _tentar(c, 'SenhaForte123').status_code == 200


def test_bloqueio_global_trava_ataque_de_varias_origens(utilizadores):
    from apps.accounts import bloqueio_login
    for i in range(bloqueio_login.MAX_FALHAS_GLOBAL):
        c = APIClient()
        r = _tentar(c, HTTP_X_REAL_IP=f'origem-{i}')
        assert r.status_code in (401, 429)
    r = _tentar(APIClient(), 'SenhaForte123', HTTP_X_REAL_IP='origem-nova')
    assert r.status_code == 429 and r.data['bloqueado'] is True


def test_falhas_do_codigo_2fa_tambem_bloqueiam(utilizadores):
    _, admin = utilizadores
    admin.totp_ativo = True
    admin.totp_secret = 'JBSWY3DPEHPK3PXP'
    admin.save()
    c = APIClient()
    for _i in range(2):
        r = c.post('/api/v1/auth/login/', {'email': 'admin.s@sige.mz', 'password': 'SenhaForte123', 'codigo_2fa': '000000'},
                   format='json')
        assert r.status_code == 401 and r.data.get('requer_2fa')
    r = c.post('/api/v1/auth/login/', {'email': 'admin.s@sige.mz', 'password': 'SenhaForte123', 'codigo_2fa': '000000'},
               format='json')
    assert r.status_code == 429 and r.data['bloqueado'] is True


def test_estado_do_bloqueio_nao_guarda_identificador_em_claro(utilizadores):
    from apps.accounts.models import BloqueioLogin
    c = APIClient()
    _tentar(c)
    assert BloqueioLogin.objects.exists()
    assert not BloqueioLogin.objects.filter(chave__icontains='admin').exists()


def test_bloqueio_nao_afecta_outro_utilizador(utilizadores):
    escola, _ = utilizadores
    Usuario.objects.create_user(email='outro.s@sige.mz', password='OutraSenha123', role='ADMIN_ESCOLA', escola=escola)
    c = APIClient()
    for _i in range(3):
        c.post('/api/v1/auth/login/', {'email': 'admin.s@sige.mz', 'password': 'errada'}, format='json')
    r = c.post('/api/v1/auth/login/', {'email': 'outro.s@sige.mz', 'password': 'OutraSenha123'}, format='json')
    assert r.status_code == 200