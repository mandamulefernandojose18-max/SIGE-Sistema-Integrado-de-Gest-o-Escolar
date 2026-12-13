"""Calendário escolar: o que cada perfil pode fazer pela API."""
import base64
import datetime

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.documentos.models import CalendarioEscolar, DocumentoCalendarioOficial
from tests.test_calendario_documentos import director_a, director_b, escola_a, escola_b  # noqa: F401

BASE = '/api/v1/documentos/calendario/'

APROVAM = ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA']
GEREM_DOCUMENTO = APROVAM + ['DAP']
PROPOEM = GEREM_DOCUMENTO + ['CHEFE_SECRETARIA']
TODOS = PROPOEM + ['SECRETARIA', 'FINANCEIRO', 'PROFESSOR', 'ALUNO', 'ENCARREGADO']


def _cliente(papel, escola):
    user = Usuario.objects.create_user(
        email=f'{papel.lower()}@sige.mz', nome=papel, role=papel, password='password123',
        escola=None if papel == 'SUPERADMIN' else escola)
    # Token JWT verdadeiro, como no navegador: é o middleware que identifica a escola
    # (o Super Admin indica a escola em inspecção em X-Tenant-ID, como faz o painel)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}',
                  HTTP_X_TENANT_ID=str(escola.id))
    return c


def _evento(escola, **campos):
    campos.setdefault('status_aprovacao', 'PROPOSTO_DAP')
    return CalendarioEscolar.objects.create(escola=escola, titulo='Evento', data_inicio=datetime.date(2026, 3, 9), **campos)


def _documento(escola):
    return DocumentoCalendarioOficial.objects.create(
        escola=escola, titulo='Oficial', nome_arquivo='oficial.pdf', conteudo_base64=base64.b64encode(b'%PDF-1.4').decode())


@pytest.mark.django_db
@pytest.mark.parametrize('papel', TODOS)
def test_todos_os_perfis_consultam_e_descarregam(escola_a, papel):
    ev = _evento(escola_a, nome_documento='a.pdf', documento_base64=base64.b64encode(b'%PDF-1.4').decode())
    _documento(escola_a)
    c = _cliente(papel, escola_a)
    if papel in ('ALUNO', 'ENCARREGADO'):
        # Aluno/encarregado só descarregam o PDF oficial depois de a Direcção Pedagógica autorizar.
        assert c.get(BASE + 'download_documento_oficial/').status_code == 403
        escola_a.portal_exportacao_pdf = True
        escola_a.portal_exportacao_documentos = ['CALENDARIO']
        escola_a.save()
    for caminho in ['', f'{ev.id}/', f'{ev.id}/download_anexo/', 'documento_oficial/', 'download_documento_oficial/', 'modelo_csv/']:
        assert c.get(BASE + caminho).status_code == 200, caminho


@pytest.mark.django_db
@pytest.mark.parametrize('papel', TODOS)
def test_propor_e_importar(escola_a, papel):
    c = _cliente(papel, escola_a)
    novo = c.post(BASE, {'titulo': 'Reunião', 'data_inicio': '2026-04-01', 'status_aprovacao': 'APROVADO_DIRECTOR'}, format='json')
    lote = c.post(BASE + 'importar_ficheiro/', {'eventos': [{'titulo': 'Teste', 'data_inicio': '2026-04-02'}]}, format='json')
    if papel in PROPOEM:
        assert (novo.status_code, lote.status_code) == (201, 200), (novo.data, lote.data)
        eventos = CalendarioEscolar.objects.filter(escola=escola_a)
        assert eventos.count() == 2
        assert {e.status_aprovacao for e in eventos} == {'PROPOSTO_DAP'}
        assert all(e.aprovado_por is None for e in eventos)
    else:
        assert (novo.status_code, lote.status_code) == (403, 403)
        assert not CalendarioEscolar.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize('papel', TODOS)
def test_aprovar_editar_e_remover(escola_a, papel):
    ev = _evento(escola_a)
    c = _cliente(papel, escola_a)
    editar = c.patch(f'{BASE}{ev.id}/', {'titulo': 'Alterado'}, format='json').status_code
    aprovar = c.post(f'{BASE}{ev.id}/aprovar/').status_code
    ev.refresh_from_db()
    estado, titulo = ev.status_aprovacao, ev.titulo
    remover = c.delete(f'{BASE}{ev.id}/').status_code
    existe = CalendarioEscolar.objects.filter(id=ev.id).exists()
    if papel in APROVAM:
        assert (editar, aprovar, remover) == (200, 200, 204)
        assert (estado, titulo, existe) == ('APROVADO_DIRECTOR', 'Alterado', False)
    else:
        assert (editar, aprovar, remover) == (403, 403, 403)
        assert (estado, titulo, existe) == ('PROPOSTO_DAP', 'Evento', True)


@pytest.mark.django_db
@pytest.mark.parametrize('papel', TODOS)
def test_documento_oficial(escola_a, papel):
    _documento(escola_a)
    c = _cliente(papel, escola_a)
    payload = {'titulo': 'Novo', 'nome_arquivo': 'novo.pdf', 'conteudo_base64': base64.b64encode(b'%PDF-1.4 novo').decode()}
    carregar = c.post(BASE + 'carregar_documento_oficial/', payload, format='json').status_code
    remover_post = c.post(BASE + 'remover_documento_oficial/').status_code
    if papel in GEREM_DOCUMENTO:
        assert (carregar, remover_post) == (200, 200)
        assert not DocumentoCalendarioOficial.objects.exists()
    else:
        assert (carregar, remover_post, c.delete(BASE + 'remover_documento_oficial/').status_code) == (403, 403, 403)
        assert DocumentoCalendarioOficial.objects.count() == 1


@pytest.mark.django_db
def test_ninguem_muda_a_escola_nem_a_aprovacao_ao_editar(escola_a, escola_b, director_a):
    ev = _evento(escola_a)
    c = APIClient()
    c.force_authenticate(director_a)
    r = c.patch(f'{BASE}{ev.id}/', {'escola': str(escola_b.id), 'status_aprovacao': 'APROVADO_DIRECTOR',
                                    'aprovado_por': str(director_a.id), 'criado_por': str(director_a.id)}, format='json')
    assert r.status_code == 200
    ev.refresh_from_db()
    assert (ev.escola_id, ev.status_aprovacao, ev.aprovado_por, ev.criado_por) == (escola_a.id, 'PROPOSTO_DAP', None, None)


@pytest.mark.django_db
def test_criar_ignora_a_escola_enviada_pelo_cliente(escola_a, escola_b, director_a):
    c = APIClient()
    c.force_authenticate(director_a)
    r = c.post(BASE, {'titulo': 'X', 'data_inicio': '2026-04-01', 'escola': str(escola_b.id)}, format='json')
    assert r.status_code == 201
    assert CalendarioEscolar.objects.get().escola_id == escola_a.id


@pytest.mark.django_db
def test_outra_escola_nao_aprova_nem_remove(escola_a, director_b):
    ev = _evento(escola_a)
    c = APIClient()
    c.force_authenticate(director_b)
    assert c.post(f'{BASE}{ev.id}/aprovar/').status_code == 404
    assert c.delete(f'{BASE}{ev.id}/').status_code == 404
    assert CalendarioEscolar.objects.filter(id=ev.id, status_aprovacao='PROPOSTO_DAP').exists()


@pytest.mark.django_db
def test_super_admin_sem_escola_escolhida_recebe_400(db):
    admin = Usuario.objects.create_user(email='sa@sige.mz', nome='SA', role='SUPERADMIN', password='password123')
    c = APIClient()
    c.force_authenticate(admin)
    r = c.post(BASE, {'titulo': 'X', 'data_inicio': '2026-04-01'}, format='json')
    assert r.status_code == 400
