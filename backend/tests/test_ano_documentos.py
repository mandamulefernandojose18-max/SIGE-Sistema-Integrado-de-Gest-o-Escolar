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


def test_portal_do_aluno_mostra_as_notas_do_ano_escolhido(cenario):
    escola, turma, aluno, cliente = cenario
    _nota_2026(escola, turma, aluno)
    _passar_para_2027(escola, aluno)
    escola.permitir_visualizacao_notas = True
    escola.publicacao_notas_trimestre = 'TODOS'
    escola.save()

    url = f'/api/v1/alunos/me/notas/?aluno_id={aluno.id}'
    antigo = cliente.get(url + '&anoLetivo=2026').data['data']
    assert antigo['anoLetivo'] == '2026'
    assert [d['t1'] for d in antigo['disciplinas'] if d['t1'] is not None]
    actual = cliente.get(url + '&anoLetivo=2027').data['data']
    assert not [d['t1'] for d in actual['disciplinas'] if d['t1'] is not None]
    assert cliente.get(url + '&anoLetivo=2019').status_code == 404


def _concluir_a_10a(escola, turma, aluno):
    """Aprovação em todas as disciplinas do plano da 10ª, em 2026."""
    from common.utils.avaliacoes_mocambique import obter_disciplinas_plano_curricular
    for n, item in enumerate(obter_disciplinas_plano_curricular(aluno, escola), 1):
        disciplina = Disciplina.objects.create(escola=escola, nome=item['nome'], codigo=f'D{n}')
        for periodo in ('1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE'):
            Nota.objects.create(escola=escola, aluno=aluno, turma=turma, disciplina=disciplina, periodo=periodo,
                                teste1=15, teste2=15, trabalho=15, avaliacao_trimestral=15)


def test_certificado_da_classe_concluida_depois_de_passar_de_ano(cenario):
    escola, turma, aluno, cliente = cenario
    _concluir_a_10a(escola, turma, aluno)
    _passar_para_2027(escola, aluno)

    for sufixo in ('?anoLetivo=2026', ''):
        resposta = cliente.get(f'/api/v1/impressao/certificado/{aluno.id}/{sufixo}')
        assert resposta.status_code == 200, (sufixo, resposta.data)
        assert resposta.data['grauAno'] == '10ª Classe'
        assert resposta.data['anoConclusao'] == '2026'
    aluno.refresh_from_db()
    assert aluno.turma.ano_letivo == '2027' and aluno.classe == '11ª Classe'


def test_certificados_em_lote_da_turma_antiga_incluem_quem_passou_de_ano(cenario):
    escola, turma, aluno, cliente = cenario
    _concluir_a_10a(escola, turma, aluno)
    _passar_para_2027(escola, aluno)

    lote = cliente.get(f'/api/v1/impressao/lote/turma/{turma.id}/?tipo=CERTIFICADO').data
    assert lote['total'] == 1
    assert lote['documentos'][0]['anoConclusao'] == '2026'
    assert lote['documentos'][0]['grauAno'] == '10ª Classe'


def test_sem_aprovacao_continua_sem_certificado(cenario):
    escola, turma, aluno, cliente = cenario
    _nota_2026(escola, turma, aluno)
    _passar_para_2027(escola, aluno)
    assert cliente.get(f'/api/v1/impressao/certificado/{aluno.id}/').status_code == 403
