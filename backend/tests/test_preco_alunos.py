"""Preço pelos alunos activos: actualiza sozinho e notifica a cada mudança (SQLite em memória)."""
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.alunos.models import Aluno
from apps.tenants import preco_alunos
from apps.tenants.models import (AvisoSector, Escola, Pacote, SaasAssinatura, SaasLogAssinatura, SaasPlano,
                                 SaasPrecoAlunos)

ESCALOES = [{'de': 1, 'ate': 1, 'preco_unidade': 100, 'minimo_mensal': 100},
            {'de': 2, 'ate': None, 'preco_unidade': 90, 'minimo_mensal': 100}]


def _escola(n, facturar=True, pacote=None):
    pacote = pacote or Pacote.objects.create(codigo=f'por-aluno-{n}', nome=f'Por aluno {n}', preco_mensal=Decimal('100'),
                                             escaloes=ESCALOES)
    escola = Escola.objects.create(nome=f'Escola {n}', nif_cnpj=f'70000000{n}', email=f'preco{n}@sige.edu.mz',
                                   status='ATIVA', pacote=pacote, facturar_por_pacote=facturar)
    SaasAssinatura.objects.create(instituicao=escola, plano=SaasPlano.objects.get_or_create(
        nome='Base preço', defaults={'preco_mensal': Decimal('100')})[0], proxima_fatura_em=timezone.localdate())
    return escola


def _aluno(escola, n):
    return Aluno.objects.create(escola=escola, nome=f'Teste {n}', genero='M', data_nascimento='2010-01-01')


def _titulo(escola, sector):
    return AvisoSector.objects.get(escola=escola, sector=sector, atendido_em=None).titulo


@pytest.mark.django_db
def test_entrada_e_saida_de_aluno_actualizam_o_preco_e_notificam(django_capture_on_commit_callbacks):
    escola = _escola(1)
    with django_capture_on_commit_callbacks(execute=True):
        primeiro = _aluno(escola, 1)
    assert SaasPrecoAlunos.objects.get(escola=escola).mensalidade == Decimal('100')

    with django_capture_on_commit_callbacks(execute=True):
        _aluno(escola, 2)
    assert SaasPrecoAlunos.objects.get(escola=escola).mensalidade == Decimal('180')
    # uma só notificação por atender em cada portal, com o último valor
    assert '1 → 2' in _titulo(escola, 'direccao') and '180 MZN' in _titulo(escola, 'superadmin')

    with django_capture_on_commit_callbacks(execute=True):
        primeiro.status = 'TRANSFERIDO'
        primeiro.save()
    assert SaasPrecoAlunos.objects.get(escola=escola).alunos == 1
    assert '2 → 1' in _titulo(escola, 'direccao')
    assert SaasLogAssinatura.objects.filter(instituicao=escola, accao='ACTUALIZAR_PRECO_ALUNOS').count() == 3


@pytest.mark.django_db
def test_importacao_numa_transaccao_notifica_uma_vez(django_capture_on_commit_callbacks):
    escola = _escola(2)
    with django_capture_on_commit_callbacks(execute=True):
        for n in range(10, 15):
            _aluno(escola, n)
    assert SaasLogAssinatura.objects.filter(instituicao=escola).count() == 1
    assert AvisoSector.objects.filter(escola=escola).count() == 2


@pytest.mark.django_db
def test_transferencia_para_outra_escola_actualiza_as_duas(django_capture_on_commit_callbacks):
    origem = _escola(3)
    destino = _escola(4, pacote=origem.pacote)
    with django_capture_on_commit_callbacks(execute=True):
        aluno = _aluno(origem, 20)
    with django_capture_on_commit_callbacks(execute=True):
        aluno = Aluno.objects.get(pk=aluno.pk)
        aluno.escola = destino
        aluno.save()
    assert SaasPrecoAlunos.objects.get(escola=origem).alunos == 0
    assert SaasPrecoAlunos.objects.get(escola=destino).alunos == 1


@pytest.mark.django_db
def test_plano_por_escaloes_nunca_fica_em_contrato_fixo_e_reconciliar_apanha_o_update_em_massa():
    escola = _escola(5, facturar=False)
    assert Escola.objects.get(pk=escola.pk).facturar_por_pacote
    _aluno(escola, 30)                                  # sem commit: os sinais não correm
    assert preco_alunos.reconciliar() == 0              # primeira leitura: grava a base sem notificar
    assert not AvisoSector.objects.exists()
    Aluno.objects.filter(escola=escola).update(status='EVADIDO')
    assert preco_alunos.reconciliar() == 1
    assert '1 → 0' in _titulo(escola, 'superadmin') and '1 → 0' in _titulo(escola, 'direccao')
    assert preco_alunos.reconciliar() == 0              # sem mudança, sem nova notificação


@pytest.mark.django_db
def test_plano_sem_escaloes_nao_notifica(django_capture_on_commit_callbacks):
    fixo = Pacote.objects.create(codigo='fixo-pa', nome='Fixo PA', preco_mensal=Decimal('900'))
    escola = _escola(6, pacote=fixo)
    with django_capture_on_commit_callbacks(execute=True):
        _aluno(escola, 40)
    assert not SaasPrecoAlunos.objects.exists() and not AvisoSector.objects.exists()
