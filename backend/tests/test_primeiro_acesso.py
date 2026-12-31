"""Troca obrigatória da senha inicial: ligada por omissão em produção; ligada, só deixa passar o essencial."""
import uuid

import pytest
from django.test import override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano


@pytest.fixture
def escola(db):
    plano, _ = Plano.objects.get_or_create(nome='Profissional', defaults={'max_alunos': 1000, 'preco': 3500})
    return Escola.objects.create(nome='Escola PA', codigo_escola='0101S077', nif_cnpj='100000077',
                                 email='pa@sige.mz', plano=plano, status='ATIVA')


def _cliente(role, escola, redefinida):
    u = Usuario.objects.create_user(email=f'{role.lower()}.{uuid.uuid4().hex[:8]}@sige.mz', nome=role, role=role,
                                    escola=None if role == 'SUPERADMIN' else escola, password='password123')
    u.senha_redefinida = redefinida
    u.save(update_fields=['senha_redefinida'])
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    return c


def test_a_regra_vem_ligada_por_omissao_nas_definicoes(monkeypatch):
    """Sem a variável de ambiente, a definição de produção é True (não pode ficar esquecida desligada)."""
    import importlib
    import os
    monkeypatch.delenv('EXIGIR_TROCA_PRIMEIRO_ACESSO', raising=False)
    from config.settings import base
    assert importlib.reload(base).EXIGIR_TROCA_PRIMEIRO_ACESSO is True
    monkeypatch.setenv('EXIGIR_TROCA_PRIMEIRO_ACESSO', 'False')
    assert importlib.reload(base).EXIGIR_TROCA_PRIMEIRO_ACESSO is False
    monkeypatch.delenv('EXIGIR_TROCA_PRIMEIRO_ACESSO')
    importlib.reload(base)


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=False)
def test_desligada_nao_bloqueia_ninguem(escola):
    r = _cliente('DIRECTOR_ESCOLA', escola, redefinida=False).get('/api/v1/turmas/')
    assert r.status_code != 403 or r.json().get('codigo') != 'PRIMEIRO_ACESSO'


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
def test_com_a_senha_inicial_a_api_recusa_com_o_codigo_primeiro_acesso(escola):
    r = _cliente('DIRECTOR_ESCOLA', escola, redefinida=False).get('/api/v1/turmas/')
    assert r.status_code == 403
    assert r.json()['codigo'] == 'PRIMEIRO_ACESSO'


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
def test_deixa_trocar_a_senha_e_ler_o_proprio_perfil(escola):
    c = _cliente('DIRECTOR_ESCOLA', escola, redefinida=False)
    assert c.get('/api/v1/auth/me/').status_code == 200
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': 'password123', 'nova_senha': 'UmaSenhaNova!2026'}, format='json')
    assert r.status_code == 200, r.content
    # depois da troca já não há bloqueio
    assert c.get('/api/v1/turmas/').json().get('codigo') != 'PRIMEIRO_ACESSO'


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
@pytest.mark.parametrize('role', ['DIRECTOR_ESCOLA', 'PROFESSOR', 'ALUNO'])
def test_quem_ja_trocou_a_senha_passa(escola, role):
    r = _cliente(role, escola, redefinida=True).get('/api/v1/auth/me/')
    assert r.status_code == 200


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
def test_super_admin_fica_de_fora(escola):
    r = _cliente('SUPERADMIN', escola, redefinida=False).get('/api/v1/auth/stats')
    assert r.status_code != 403 or r.json().get('codigo') != 'PRIMEIRO_ACESSO'


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
@pytest.mark.parametrize('role', ['ALUNO', 'ENCARREGADO'])
def test_aluno_e_encarregado_nao_sao_obrigados_a_trocar(escola, role):
    r = _cliente(role, escola, redefinida=False).get('/api/v1/turmas/')
    assert r.status_code != 403 or r.json().get('codigo') != 'PRIMEIRO_ACESSO'


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
def test_rotas_publicas_e_login_continuam_abertas(escola):
    c = APIClient(raise_request_exception=False)
    assert c.get('/health/').status_code == 200
    r = c.post('/api/v1/auth/login/', {'email': 'x@sige.mz', 'password': 'x'}, format='json')
    assert r.status_code in (400, 401)


@override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)
def test_sem_token_nao_ha_resposta_primeiro_acesso(escola):
    r = APIClient(raise_request_exception=False).get('/api/v1/turmas/')
    assert r.status_code == 401
