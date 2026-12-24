"""Formação de turmas no ano activo: os alunos antigos entram pela matrícula do ano e o ano é do servidor."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.percurso.models import Matricula
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

URL = '/api/v1/escola-admin/turmas'


@pytest.fixture
def base(db):
    plano = Plano.objects.create(nome='PLANO_FORM', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola Form', nif_cnpj='NIF_FORM1', email='form@sige.mz', status='ATIVA',
                                   plano=plano, ano_letivo_ativo='2027')
    user = Usuario.objects.create_user(email='dir@form.mz', password='senha-forte-123', nome='Direccao',
                                       role='ADMIN_ESCOLA', escola=escola, senha_redefinida=True)
    client = APIClient()
    client.force_authenticate(user)
    return escola, client


def _aluno(escola, codigo, **extra):
    dados = {'escola': escola, 'matricula': codigo, 'nome': codigo, 'classe': '8ª Classe', 'genero': 'M',
             'data_nascimento': '2012-01-01', 'ano_ingresso': '2026'}
    dados.update(extra)
    return Aluno.objects.create(**dados)


def test_antigo_com_matricula_do_ano_e_enturmado_na_classe_da_matricula(base):
    escola, client = base
    antiga = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='7ª Classe', ano_letivo='2026')
    renovado = _aluno(escola, 'FORM_1', turma=antiga)
    matricula = Matricula.objects.create(escola=escola, aluno=renovado, ano_lectivo='2027', classe='8ª Classe')
    sem_resultado = _aluno(escola, 'FORM_2', turma=antiga)
    nunca_frequentou = _aluno(escola, 'FORM_3')

    previa = client.get(f'{URL}/previa-formacao-automatica', {'ano_letivo': 'TODOS'}).json()
    assert previa['ano_letivo'] == '2027'
    assert previa['total_alunos_pendentes'] == 2
    assert previa['aguardam_matricula'] == 1

    res = client.post(f'{URL}/gerar-e-enturmar-automatico', {'capacidade_maxima': 50}, format='json')
    assert res.status_code == 200, res.content
    assert res.json()['total_alunos_alocados'] == 2

    for aluno in (renovado, sem_resultado, nunca_frequentou):
        aluno.refresh_from_db()
    matricula.refresh_from_db()
    assert (renovado.classe, renovado.turma.ano_letivo) == ('8ª Classe', '2027')
    assert matricula.turma_id == renovado.turma_id
    assert nunca_frequentou.turma_id == renovado.turma_id
    assert sem_resultado.turma_id == antiga.id


def test_provisoria_nao_entra(base):
    escola, client = base
    aluno = _aluno(escola, 'FORM_4')
    Matricula.objects.create(escola=escola, aluno=aluno, ano_lectivo='2027', classe='9ª Classe', tipo='PROVISORIA')

    res = client.post(f'{URL}/gerar-e-enturmar-automatico', {}, format='json')

    assert res.status_code == 400
    assert not Turma.objects.filter(escola=escola).exists()


def test_turma_nova_recebe_o_ano_activo(base):
    escola, client = base
    _aluno(escola, 'FORM_5')

    lote = client.post(f'{URL}/criar-lote', {'grau_ano': '8ª Classe', 'quantidade': 1,
                                            'distribuir_automaticamente': True}, format='json')
    assert lote.status_code == 201, lote.content
    assert lote.json()['alocados_count'] == 1
    uma = client.post(URL, {'nome': 'Turma 9', 'grau_ano': '8ª Classe'}, format='json')
    assert uma.status_code == 201, uma.content

    assert set(Turma.objects.filter(escola=escola).values_list('ano_letivo', flat=True)) == {'2027'}
