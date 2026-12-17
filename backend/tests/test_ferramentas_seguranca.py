"""Gateway de SMS: anti-SSRF nos endereços configurados e segredo de webhook aleatório por escola."""
import uuid

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.ferramentas.models import ConfiguracaoGateway
from apps.tenants.models import Escola, Plano

SEGREDO_ANTIGO = 'sige-secret-webhook-sms-2026'


def _escola(codigo, nif):
    plano, _ = Plano.objects.get_or_create(nome='Profissional', defaults={'max_alunos': 1000, 'preco': 3500})
    return Escola.objects.create(nome=f'Escola {codigo}', codigo_escola=codigo, nif_cnpj=nif,
                                 email=f'{codigo.lower()}@sige.mz', plano=plano, status='ATIVA')


def _director(escola):
    u = Usuario.objects.create_user(email=f'dir.{uuid.uuid4().hex[:8]}@sige.mz', nome='Director', role='DIRECTOR_ESCOLA',
                                    escola=escola, password='password123')
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    return c


@pytest.mark.django_db
def test_segredo_do_webhook_e_aleatorio_e_diferente_por_escola():
    a, b = ConfiguracaoGateway.objects.create(escola=_escola('0101S081', '100000081')), \
        ConfiguracaoGateway.objects.create(escola=_escola('0101S082', '100000082'))
    assert a.webhook_secret_sms and b.webhook_secret_sms
    assert a.webhook_secret_sms != b.webhook_secret_sms
    assert SEGREDO_ANTIGO not in (a.webhook_secret_sms, b.webhook_secret_sms)
    assert len(a.webhook_secret_sms) >= 32


@pytest.mark.django_db
@pytest.mark.parametrize('campo', ['android_gateway_url', 'whatsapp_api_url'])
@pytest.mark.parametrize('url', [
    'http://gateway.exemplo.mz/sms',            # sem https
    'file:///etc/passwd',
    'https://localhost/sms',                    # resolve para o próprio servidor
    'https://backend:8000/api/v1/',             # contentor interno
])
def test_configuracao_recusa_enderecos_inseguros(campo, url):
    c = _director(_escola('0101S083', '100000083'))
    r = c.post('/api/v1/ferramentas/configuracao/', {campo: url}, format='json')
    assert r.status_code == 400, r.content
    assert r.json()['success'] is False


@pytest.mark.django_db
def test_configuracao_aceita_campos_vazios_e_grava_o_resto():
    escola = _escola('0101S084', '100000084')
    c = _director(escola)
    r = c.post('/api/v1/ferramentas/configuracao/', {'android_gateway_url': '', 'mpesa_shortcode': '123456'}, format='json')
    assert r.status_code == 200, r.content
    cfg = ConfiguracaoGateway.objects.get(escola=escola)
    assert cfg.mpesa_shortcode == '123456' and cfg.android_gateway_url == ''
