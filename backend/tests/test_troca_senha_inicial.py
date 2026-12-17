"""Troca da senha inicial: a nova senha tem de ser realmente nova (senão a conta ficava em 1.º acesso em ciclo)."""
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano

TELEFONE = '841234567'


@pytest.fixture
def conta(db):
    plano, _ = Plano.objects.get_or_create(nome='Profissional', defaults={'max_alunos': 1000, 'preco': 3500})
    escola = Escola.objects.create(nome='Escola TS', codigo_escola='0101S078', nif_cnpj='100000078',
                                   email='ts@sige.mz', plano=plano, status='ATIVA')
    u = Usuario.objects.create_user(email='ts.prof@sige.mz', nome='Prof TS', role='PROFESSOR', escola=escola, password=TELEFONE)
    u.telefone = TELEFONE
    u.senha_redefinida = False
    u.save(update_fields=['telefone', 'senha_redefinida'])
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    return c, u


@pytest.mark.parametrize('nova', [TELEFONE, '84 123 4567', '+258841234567'])
def test_recusa_nova_senha_igual_a_inicial(conta, nova):
    c, u = conta
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': TELEFONE, 'nova_senha': nova}, format='json')
    assert r.status_code == 400, nova
    assert 'inicial' in r.json()['message'].lower()
    u.refresh_from_db()
    assert u.senha_redefinida is False and u.check_password(TELEFONE)


def test_aceita_senha_diferente_e_sai_do_primeiro_acesso(conta):
    c, u = conta
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': TELEFONE, 'nova_senha': 'Kx7#mQ2vTz9p'}, format='json')
    assert r.status_code == 200, r.content
    u.refresh_from_db()
    assert u.senha_redefinida is True and u.check_password('Kx7#mQ2vTz9p')


def test_quem_ja_trocou_nao_pode_voltar_a_senha_inicial(conta):
    c, u = conta
    u.set_password('Kx7#mQ2vTz9p')
    u.senha_redefinida = True
    u.save(update_fields=['password', 'senha_redefinida'])
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': 'Kx7#mQ2vTz9p', 'nova_senha': TELEFONE}, format='json')
    assert r.status_code == 400
    u.refresh_from_db()
    assert u.senha_redefinida is True
