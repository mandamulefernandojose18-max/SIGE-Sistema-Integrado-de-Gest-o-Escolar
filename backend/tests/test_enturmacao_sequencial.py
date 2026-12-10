"""A enturmação automática enche cada turma até à capacidade máxima antes de passar à seguinte."""
import pytest
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from apps.alunos.models import Aluno
from apps.turmas.views import executar_distribuicao_alunos


@pytest.mark.django_db
def test_turma_seguinte_so_recebe_depois_de_a_anterior_encher():
    plano = Plano.objects.create(nome='PLANO_ENT', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola Ent', nif_cnpj='NIF_ENT1', email='ent@sige.mz', status='ATIVA', plano=plano)
    t10 = Turma.objects.create(escola=escola, nome='Turma 10', grau_ano='8ª Classe', ano_letivo='2026', capacidade_maxima=3)
    t2 = Turma.objects.create(escola=escola, nome='Turma 2', grau_ano='8ª Classe', ano_letivo='2026', capacidade_maxima=3)
    t1 = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='8ª Classe', ano_letivo='2026', capacidade_maxima=3)
    for i in range(8):
        Aluno.objects.create(escola=escola, matricula=f'ENT_{i:03d}', nome=f'Aluno {i}', classe='8ª Classe',
                             data_nascimento='2012-01-01', genero='F' if i % 2 else 'M')

    alocados, _ = executar_distribuicao_alunos(escola, [t10, t2, t1], grau_ano='8ª Classe', criterio='ALFABETICO')

    assert alocados == 8
    assert t1.alunos.count() == 3
    assert t2.alunos.count() == 3
    assert t10.alunos.count() == 2


@pytest.mark.django_db
def test_nunca_excede_a_capacidade_maxima():
    plano = Plano.objects.create(nome='PLANO_ENT2', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola Ent2', nif_cnpj='NIF_ENT2', email='ent2@sige.mz', status='ATIVA', plano=plano)
    t1 = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='8ª Classe', ano_letivo='2026', capacidade_maxima=2)
    for i in range(3):
        Aluno.objects.create(escola=escola, matricula=f'ENX_{i:03d}', nome=f'Aluno {i}', classe='8ª Classe',
                             data_nascimento='2012-01-01', genero='M')

    alocados, _ = executar_distribuicao_alunos(escola, [t1], grau_ano='8ª Classe', criterio='ALFABETICO')

    assert alocados == 2
    assert t1.alunos.count() == 2
