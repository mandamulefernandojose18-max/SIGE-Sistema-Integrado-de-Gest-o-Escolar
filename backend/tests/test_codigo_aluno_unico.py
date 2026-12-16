import pytest

from apps.alunos.models import Aluno
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from common.utils.codigo_utilizador import codigo_aluno_valido, partes_do_codigo_aluno


@pytest.mark.django_db
def test_sequencial_do_codigo_nunca_se_repete_entre_turmas_da_mesma_classe_area():
    plano = Plano.objects.create(nome='PLANO_COD', preco=1500, duracao_dias=30)
    escola = Escola.objects.create(
        nome='Escola Codigo', nif_cnpj='NIF_COD', email='cod@sige.mz', status='ATIVA', plano=plano,
    )
    t2 = Turma.objects.create(escola=escola, nome='Turma 2', grau_ano='11ª Classe', ano_letivo='2026', area='Ciências com Geografia')
    t4 = Turma.objects.create(escola=escola, nome='Turma 4', grau_ano='11ª Classe', ano_letivo='2026', area='Ciências com Geografia')

    codigos = []
    for i, turma in enumerate([t2, t4, t2, t4, t2]):
        a = Aluno.objects.create(
            escola=escola, turma=turma, matricula='x', nome=f'Aluno {i}',
            data_nascimento='2009-01-01', genero='M', ano_ingresso='2026',
            area='Ciências com Geografia',
        )
        codigos.append(a.matricula)

    assert len(set(codigos)) == len(codigos)
    assert all(codigo_aluno_valido(c, escola.codigo_escola) for c in codigos)
    sequenciais = [partes_do_codigo_aluno(c)['seq'] for c in codigos]
    assert len(set(sequenciais)) == len(sequenciais)
