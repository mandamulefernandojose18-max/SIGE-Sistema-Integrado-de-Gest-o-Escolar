"""Contas oficiais da direcção (Director, DAP, Chefe da Secretaria): a sincronização nunca rebenta por código repetido.

Os registos criados aqui existem apenas na base de dados temporária dos testes.
"""
import pytest

from apps.accounts.models import Usuario
from apps.tenants.models import Escola
from apps.tenants.views import garantir_contas_institucionais_escola
from common.utils.codigo_utilizador import codigo_valido
from common.utils.geografia_mocambique import sincronizar_todos_codigos_oficiais

pytestmark = pytest.mark.django_db


def _escola():
    return Escola.objects.create(nome='Escola Contas', nif_cnpj='NIF_CONTAS', email='contas@sige.mz', status='ATIVA')


def _utilizador(escola, email, role, **extra):
    return Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, escola=escola, **extra)


def test_a_conta_com_codigo_oficial_e_a_titular_mesmo_havendo_outra_mais_antiga():
    escola = _escola()
    antiga = _utilizador(escola, 'antiga@contas.mz', 'DIRECTOR_ESCOLA')
    Usuario.objects.filter(pk=antiga.pk).update(codigo_acesso='GD0101S0001')       # código no formato antigo
    titular = _utilizador(escola, 'titular@contas.mz', 'ADMIN_ESCOLA')              # recebe código oficial ao criar
    assert codigo_valido(titular.codigo_acesso, escola.codigo_escola, 'GD')

    admin, _, _ = garantir_contas_institucionais_escola(escola)

    assert admin.pk == titular.pk


def test_as_tres_contas_da_direccao_recebem_codigos_oficiais_distintos():
    escola = _escola()
    contas = garantir_contas_institucionais_escola(escola)
    codigos = [c.codigo_acesso for c in contas]
    assert [codigo_valido(c, escola.codigo_escola, p) for c, p in zip(codigos, ('GD', 'DP', 'SECR'))] == [True] * 3
    assert len(set(codigos)) == 3
    escola.refresh_from_db()
    assert escola.codigo_gabinete_director == contas[0].codigo_acesso
    assert escola.codigo_direccao_pedagogica == contas[1].codigo_acesso
    assert escola.codigo_secretaria == contas[2].codigo_acesso


def test_sincronizacao_com_varias_contas_do_mesmo_cargo_nao_repete_codigos():
    escola = _escola()
    garantir_contas_institucionais_escola(escola)
    for papel in ('DIRECTOR_ESCOLA', 'ADMIN_ESCOLA', 'DAP', 'CHEFE_SECRETARIA'):
        _utilizador(escola, f'extra.{papel.lower()}@contas.mz', papel)

    sincronizar_todos_codigos_oficiais()
    sincronizar_todos_codigos_oficiais()  # idempotente

    codigos = [c for c in Usuario.objects.filter(escola=escola).values_list('codigo_acesso', flat=True) if c]
    assert len(codigos) == len(set(codigos))
    assert all(codigo_valido(c, escola.codigo_escola, None) for c in codigos)
