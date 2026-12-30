"""Documentos emitidos depois de mudar o ano activo mantêm o ano a que os resultados se referem."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.documentos.views import obter_dados_boletim_aluno
from apps.notas.models import Nota, TermoExame
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma


@pytest.fixture
def cenario(db):
    plano = Plano.objects.create(nome='PLANO_ANO_DOC', preco=2500, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola Secundária de Teste', nif_cnpj='NIF_ANO_DOC', email='ano.doc@sige.mz',
                                   status='ATIVA', ano_letivo_ativo='2026', plano=plano)
    Usuario.objects.create_user(email='admin.anodoc@sige.mz', password='Password123!', role='ADMIN_ESCOLA',
                                escola=escola)
    turma = Turma.objects.create(escola=escola, nome='A', grau_ano='10ª Classe', ano_letivo='2026')
    aluno = Aluno.objects.create(escola=escola, turma=turma, matricula='ANODOC_001', nome='Aluno Teste',
                                 data_nascimento='2008-05-10', genero='M')
    TermoExame.objects.create(escola=escola, aluno=aluno, turma=turma, ano_letivo='2026', numero=7,
                              aluno_nome=aluno.nome)
    cliente = APIClient()
    token = cliente.post('/api/v1/auth/login/', {'email': 'admin.anodoc@sige.mz', 'password': 'Password123!'},
                         format='json').data['token']
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    # A escola passa para 2027; o aluno concluiu em 2026
    escola.ano_letivo_ativo = '2027'
    escola.save()
    return escola, turma, aluno, cliente


def test_declaracao_e_boletim_mantem_o_ano_de_conclusao(cenario):
    _, _, aluno, cliente = cenario
    declaracao = cliente.get(f'/api/v1/impressao/declaracao/{aluno.id}/').data
    assert declaracao['anoLectivo'] == '2026'
    assert declaracao['declaracao']['anoLetivo'] == '2026'
    assert declaracao['termoExames'] == '7'
    assert cliente.get(f'/api/v1/impressao/boletim/{aluno.id}/').data['anoLectivo'] == '2026'


def test_notas_de_um_ano_nao_aparecem_no_documento_do_ano_seguinte(cenario):
    escola, turma, aluno, _ = cenario
    disciplina = Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT')
    Nota.objects.create(escola=escola, aluno=aluno, turma=turma, disciplina=disciplina, periodo='1_TRIMESTRE',
                        teste1=15, teste2=15, trabalho=15, avaliacao_trimestral=15)

    def primeiro_trimestre():
        return [d['t1'] for d in obter_dados_boletim_aluno(aluno, escola) if d['t1'] != '-']

    assert primeiro_trimestre()
    aluno.turma = Turma.objects.create(escola=escola, nome='A', grau_ano='10ª Classe', ano_letivo='2027')
    aluno.save()
    assert not primeiro_trimestre()


def _passar_para_2027(escola, aluno):
    aluno.turma = Turma.objects.create(escola=escola, nome='B', grau_ano='11ª Classe', ano_letivo='2027')
    aluno.classe = '11ª Classe'
    aluno.save()


def _nota_2026(escola, turma, aluno):
    disciplina = Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT')
    Nota.objects.create(escola=escola, aluno=aluno, turma=turma, disciplina=disciplina, periodo='1_TRIMESTRE',
                        teste1=15, teste2=15, trabalho=15, avaliacao_trimestral=15)


def test_pedir_um_ano_da_o_documento_desse_ano(cenario):
    escola, turma, aluno, cliente = cenario
    _nota_2026(escola, turma, aluno)
    _passar_para_2027(escola, aluno)

    actual = cliente.get(f'/api/v1/impressao/boletim/{aluno.id}/').data
    assert actual['anoLectivo'] == '2027'

    antigo = cliente.get(f'/api/v1/impressao/boletim/{aluno.id}/?anoLetivo=2026').data
    assert antigo['anoLectivo'] == '2026'
    assert antigo['aluno']['turma']['grau_ano'] == '10ª Classe'
    assert [d['t1'] for d in antigo['disciplinas'] if d['t1'] != '-']

    declaracao = cliente.get(f'/api/v1/impressao/declaracao/{aluno.id}/?anoLetivo=2026').data
    assert declaracao['anoLectivo'] == '2026'
    assert declaracao['termoExames'] == '7'

    for formato in ('pdf', 'docx', 'xlsx'):
        resposta = cliente.get(f'/api/v1/impressao/boletim/{aluno.id}/{formato}/?anoLetivo=2026&carimbo=nao')
        assert resposta.status_code == 200, formato
        assert '2026' in resposta['Content-Disposition']

    aluno.refresh_from_db()   # a escolha do ano nunca se grava no cadastro
    assert aluno.turma.ano_letivo == '2027' and aluno.classe == '11ª Classe'


def test_ano_sem_registo_nao_inventa_documento(cenario):
    _, _, aluno, cliente = cenario
    assert cliente.get(f'/api/v1/impressao/boletim/{aluno.id}/?anoLetivo=2019').status_code == 404


def test_turma_de_um_ano_anterior_mantem_os_seus_alunos(cenario):
    escola, turma, aluno, cliente = cenario
    _nota_2026(escola, turma, aluno)
    _passar_para_2027(escola, aluno)

    destinatarios = cliente.get(f'/api/v1/impressao/turma/{turma.id}/alunos/').data['data']
    assert [a['id'] for a in destinatarios] == [str(aluno.id)]

    lote = cliente.get(f'/api/v1/impressao/lote/turma/{turma.id}/?tipo=BOLETIM').data
    assert lote['total'] == 1
    assert lote['documentos'][0]['anoLectivo'] == '2026'
