"""Contas oficiais da direcção (GD/DP/SECR): a sincronização nunca rebenta por código repetido.

Os registos criados aqui existem apenas na base de dados temporária dos testes.
"""
import pytest

from apps.accounts.models import Usuario
from apps.tenants.models import Escola
from apps.tenants.views import garantir_contas_institucionais_escola
from common.utils.geografia_mocambique import sincronizar_todos_codigos_oficiais

pytestmark = pytest.mark.django_db


def _escola():
    return Escola.objects.create(nome='Escola Contas', nif_cnpj='NIF_CONTAS', email='contas@sige.mz', status='ATIVA')


def _utilizador(escola, email, role, **extra):
    return Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, escola=escola, **extra)


def test_a_conta_que_ja_tem_o_codigo_e_a_titular_mesmo_havendo_outra_mais_antiga():
    escola = _escola()
    antiga = _utilizador(escola, 'antiga@contas.mz', 'DIRECTOR_ESCOLA')
    escola.refresh_from_db()
    cod_gd = f'GD{escola.codigo_escola}'.upper()
    Usuario.objects.filter(escola=escola, codigo_acesso__iexact=cod_gd).update(codigo_acesso=None)
    titular = _utilizador(escola, 'titular@contas.mz', 'ADMIN_ESCOLA', codigo_acesso=cod_gd)

    admin, _, _ = garantir_contas_institucionais_escola(escola)

    assert admin.pk == titular.pk
    antiga.refresh_from_db()
    assert antiga.codigo_acesso != cod_gd


def test_sincronizacao_com_varias_contas_do_mesmo_cargo_nao_repete_codigos():
    escola = _escola()
    garantir_contas_institucionais_escola(escola)
    for papel in ('DIRECTOR_ESCOLA', 'ADMIN_ESCOLA', 'DAP', 'CHEFE_SECRETARIA'):
        _utilizador(escola, f'extra.{papel.lower()}@contas.mz', papel)

    sincronizar_todos_codigos_oficiais()
    sincronizar_todos_codigos_oficiais()  # idempotente

    codigos = [c for c in Usuario.objects.filter(escola=escola).values_list('codigo_acesso', flat=True) if c]
    assert len(codigos) == len(set(codigos))
    escola.refresh_from_db()
    for prefixo in ('GD', 'DP', 'SECR'):
        assert f'{prefixo}{escola.codigo_escola}'.upper() in [c.upper() for c in codigos]
