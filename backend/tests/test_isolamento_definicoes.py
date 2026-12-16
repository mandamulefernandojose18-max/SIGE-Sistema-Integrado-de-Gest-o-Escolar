"""Definições & Logótipo: o que uma instituição grava nunca pode afectar outra."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano

URL = '/api/v1/escola-admin/info'
LOGO = 'data:image/png;base64,iVBORw0KGgo='


@pytest.fixture
def duas_escolas(db):
    plano = Plano.objects.create(nome='PLANO_DEFINICOES', preco=2000, duracao_dias=30)
    a = Escola.objects.create(nome='Escola Alfa', nif_cnpj='100000001', email='alfa@sige.mz', status='ATIVA', plano=plano)
    b = Escola.objects.create(nome='Escola Beta', nif_cnpj='100000002', email='beta@sige.mz', status='ATIVA', plano=plano)
    Usuario.objects.create_user(email='dir.a@sige.mz', password='PassA123!', role='ADMIN_ESCOLA', escola=a)
    cliente = APIClient()
    token = cliente.post('/api/v1/auth/login/', {'email': 'dir.a@sige.mz', 'password': 'PassA123!'}, format='json').data['token']
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return cliente, a, b


def test_identidade_visual_gravada_so_na_propria_escola(duas_escolas):
    cliente, a, b = duas_escolas
    # Mesmo indicando a outra escola no cabeçalho, no endereço e no corpo, grava-se só na própria.
    res = cliente.put(f'{URL}?escola_id={b.id}', {
        'escola_id': str(b.id), 'logo_url': LOGO, 'usar_emblema_nacional': False,
        'tema_codigo': 'verde_esmeralda', 'galeria_logos': [{'id': 'l1', 'url': LOGO}],
        'imagem_fundo_url': LOGO,
    }, format='json', HTTP_X_TENANT_ID=str(b.id))
    assert res.status_code == 200
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.logo_base64 == LOGO and a.tema_codigo == 'verde_esmeralda'
    assert b.logo_base64 is None and b.tema_codigo == 'padrao_azul'
    assert b.galeria_logos == [] and b.imagem_fundo_base64 is None and b.usar_emblema_nacional is True


def test_escola_nao_pode_assumir_o_codigo_de_outra(duas_escolas):
    cliente, a, b = duas_escolas
    codigo_a = a.codigo_escola
    res = cliente.put(URL, {'codigo_escola': b.codigo_escola}, format='json')
    assert res.status_code == 200
    a.refresh_from_db()
    assert a.codigo_escola == codigo_a


@pytest.mark.parametrize('dono', ['outra_escola', 'superadmin'])
def test_email_de_conta_alheia_nao_a_puxa_para_a_escola(duas_escolas, dono):
    cliente, a, b = duas_escolas
    alheia = Usuario.objects.create_user(
        email='alheio@sige.mz', password='Original123!',
        role='DAP' if dono == 'outra_escola' else 'SUPERADMIN', escola=b if dono == 'outra_escola' else None,
    )
    Usuario.objects.filter(escola=a, role='DAP').delete()
    res = cliente.put(URL, {'dapEmail': 'alheio@sige.mz', 'dapSenha': 'Trocada123!'}, format='json')
    assert res.status_code == 200
    antes = alheia.escola_id
    alheia.refresh_from_db()
    assert alheia.escola_id == antes
    assert alheia.check_password('Original123!')
    assert Usuario.objects.filter(escola=a, role='DAP').count() == 1
