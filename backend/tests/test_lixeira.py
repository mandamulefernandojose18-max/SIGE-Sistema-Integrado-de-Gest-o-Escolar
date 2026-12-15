"""Lixeira do sistema: apagar envia para a lixeira, restaura, isola por escola e respeita perfis."""
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.disciplinas.models import Disciplina
from apps.lixeira.models import ItemLixeira
from apps.lixeira.services import enviar_para_lixeira, purgar_expirados
from apps.tenants.models import Escola


@pytest.fixture
def base(db):
    sa = Usuario.objects.create_superuser(email='sa.lixeira@sige.mz', password='AdminPassword2026!', nome='Super Admin')
    a = Escola.objects.create(nome='Escola Alfa Lixeira', nif_cnpj='NUIT_LX_A', email='lxa@sige.mz', status='ATIVA')
    b = Escola.objects.create(nome='Escola Beta Lixeira', nif_cnpj='NUIT_LX_B', email='lxb@sige.mz', status='ATIVA')
    c = APIClient()
    c.force_authenticate(sa)
    return {'c': c, 'a': a, 'b': b}


def _disc(escola, codigo='MAT'):
    return Disciplina.objects.create(escola=escola, nome='Matemática', codigo=codigo)


def test_apagar_fotografa_e_restaurar_devolve(base):
    d = _disc(base['a'])
    did = d.id
    item = enviar_para_lixeira(d)
    assert not Disciplina.objects.filter(id=did).exists()
    assert item.escola_id == base['a'].id and item.modulo == 'Disciplinas' and item.titulo
    r = base['c'].post(f'/api/v1/lixeira/{item.id}/restaurar/', HTTP_X_TENANT_ID=str(base['a'].id))
    assert r.status_code == 200
    assert Disciplina.objects.filter(id=did, codigo='MAT').exists()
    assert not ItemLixeira.objects.filter(id=item.id).exists()


def test_lista_isolada_por_escola(base):
    enviar_para_lixeira(_disc(base['a']))
    enviar_para_lixeira(_disc(base['b'], 'FIS'))
    r = base['c'].get('/api/v1/lixeira/', HTTP_X_TENANT_ID=str(base['a'].id))
    assert r.status_code == 200 and r.data['data']['total'] == 1
    # item de outra escola não se restaura através do tenant errado
    outro = ItemLixeira.objects.get(escola=base['b'])
    r2 = base['c'].post(f'/api/v1/lixeira/{outro.id}/restaurar/', HTTP_X_TENANT_ID=str(base['a'].id))
    assert r2.status_code == 404


def test_delete_via_api_vai_para_lixeira(base):
    d = _disc(base['a'])
    r = base['c'].delete(f'/api/v1/disciplinas/{d.id}/', HTTP_X_TENANT_ID=str(base['a'].id))
    assert r.status_code in (200, 204)
    assert ItemLixeira.objects.filter(escola=base['a'], objeto_id=str(d.id)).exists()


def test_eliminar_definitivo_e_expirados(base):
    item = enviar_para_lixeira(_disc(base['a']))
    assert base['c'].delete(f'/api/v1/lixeira/{item.id}/', HTTP_X_TENANT_ID=str(base['a'].id)).status_code == 200
    assert not ItemLixeira.objects.exists()
    i2 = enviar_para_lixeira(_disc(base['a'], 'FIS'))
    ItemLixeira.objects.filter(id=i2.id).update(expira_em=timezone.now())
    assert purgar_expirados() == 1


def test_restaurar_com_conflito_devolve_409(base):
    d = _disc(base['a'])
    item = enviar_para_lixeira(d)
    _disc(base['a'])  # mesmo código/ano: viola a unicidade
    r = base['c'].post(f'/api/v1/lixeira/{item.id}/restaurar/', HTTP_X_TENANT_ID=str(base['a'].id))
    assert r.status_code == 409
    assert ItemLixeira.objects.filter(id=item.id).exists()
