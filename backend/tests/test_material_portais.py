"""Manuais e documentação: só o Super Administrador lista e descarrega."""
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano

URL = '/api/v1/material-portais/'


def _cliente(role, escola=None):
    user = Usuario.objects.create_user(email=f'{role.lower()}@sige.mz', password='Senha12345!', role=role, escola=escola)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    return c


@pytest.mark.django_db
def test_superadmin_lista_e_descarrega():
    c = _cliente('SUPERADMIN')
    lista = c.get(URL).data['data']
    assert {i['formato'] for i in lista} == {'PDF', 'DOCX'}
    res = c.get(URL + 'descarregar/', {'id': lista[0]['id']})
    assert res.status_code == 200
    assert 'attachment' in res['Content-Disposition']


@pytest.mark.django_db
def test_so_entrega_ficheiros_da_lista():
    c = _cliente('SUPERADMIN')
    for pedido in ('', '../manage.py', 'documentacao/../../manage.py', 'nao-existe.pdf'):
        assert c.get(URL + 'descarregar/', {'id': pedido}).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize('role', ['DIRECTOR_ESCOLA', 'ADMIN_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA',
                                  'PROFESSOR', 'ALUNO', 'ENCARREGADO', 'FINANCEIRO'])
def test_outros_perfis_recusados(role):
    plano = Plano.objects.create(nome=f'P_{role}', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola', nif_cnpj=f'N_{role}', email=f'{role.lower()}@escola.mz',
                                   status='ATIVA', plano=plano, ano_letivo_ativo=2026)
    c = _cliente(role, escola)
    assert c.get(URL).status_code == 403
    assert c.get(URL + 'descarregar/', {'id': 'documentacao/x.pdf'}).status_code == 403


def test_sem_sessao_recusado():
    assert APIClient().get(URL).status_code in (401, 403)
