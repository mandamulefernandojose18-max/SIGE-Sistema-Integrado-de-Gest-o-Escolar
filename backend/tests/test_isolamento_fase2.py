"""Fase 2 do reforço de isolamento: o professor só vê as suas turmas, o financeiro não vê dados pedagógicos
e os totais financeiros não chegam ao professor nem ao DAP."""
import pytest

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.notas.models import Nota
from apps.professores.models import AlocacaoDocente, Professor
from apps.turmas.models import Turma
from tests.test_permissoes_perfis import Fabrica, _cliente, _escola, _utilizador


@pytest.fixture
def cena(db):
    class C:
        pass
    c = C()
    c.escola = _escola('0101S021', '100000021')
    director = _utilizador('DIRECTOR_ESCOLA', c.escola)
    f = Fabrica(c.escola, director)
    c.disc = f.criar(Disciplina)
    f.fixos[Disciplina] = c.disc
    c.t1 = f.criar(Turma)
    f.fixos[Turma] = c.t1
    c.t2 = f.criar(Turma, nome='Turma Alheia')
    c.a1 = f.criar(Aluno, turma=c.t1)
    c.a2 = f.criar(Aluno, turma=c.t2)
    c.prof = f.criar(Professor)
    c.outro_prof = f.criar(Professor)
    AlocacaoDocente.objects.create(escola=c.escola, professor=c.prof, disciplina=c.disc, turma=c.t1)
    for aluno, turma in ((c.a1, c.t1), (c.a2, c.t2)):
        Nota.objects.create(escola=c.escola, aluno=aluno, turma=turma, disciplina=c.disc, periodo='1_TRIMESTRE',
                            media_final=12, resultado='Aprovado')

    def cli(papel, **extra):
        if papel == 'PROFESSOR':
            extra.setdefault('professor_id', c.prof.id)
        return _cliente(_utilizador(papel, c.escola, **extra), c.escola)
    c.cli = cli
    return c


def _ids(resposta):
    dados = resposta.json()
    lista = dados.get('data', dados.get('results', dados)) if isinstance(dados, dict) else dados
    if isinstance(lista, dict):
        lista = lista.get('results', [])
    return {str(x.get('id')) for x in lista}


def test_professor_so_le_notas_das_suas_turmas(cena):
    r = cena.cli('PROFESSOR').get('/api/v1/notas/')
    assert r.status_code == 200
    turmas = {str(n.get('turma') or n.get('turma_id')) for n in (r.json().get('data') or r.json().get('results') or [])}
    assert str(cena.t2.id) not in turmas
    assert str(cena.t1.id) in turmas


def test_professor_nao_pede_turma_alheia_pelo_filtro(cena):
    r = cena.cli('PROFESSOR').get(f'/api/v1/notas/?turma_id={cena.t2.id}')
    assert r.status_code == 200
    assert (r.json().get('data') or r.json().get('results') or []) == []


def test_financeiro_nao_le_notas(cena):
    r = cena.cli('FINANCEIRO').get('/api/v1/notas/')
    assert r.status_code == 200
    assert (r.json().get('data') or r.json().get('results') or []) == []


def test_secretaria_continua_a_ler_notas(cena):
    r = cena.cli('SECRETARIA').get('/api/v1/notas/')
    assert r.status_code == 200
    assert len(r.json().get('data') or r.json().get('results') or []) == 2


def test_professor_so_lista_alunos_das_suas_turmas(cena):
    r = cena.cli('PROFESSOR').get('/api/v1/alunos/')
    assert r.status_code == 200
    ids = _ids(r)
    assert str(cena.a1.id) in ids and str(cena.a2.id) not in ids


def test_boletim_de_aluno_alheio_recusado_ao_professor(cena):
    c = cena.cli('PROFESSOR')
    assert c.get(f'/api/v1/impressao/boletim/{cena.a2.id}/pdf').status_code == 403
    assert c.get(f'/api/v1/impressao/boletim/{cena.a1.id}/pdf').status_code != 403


def test_financeiro_nao_obtem_boletim_nem_pauta(cena):
    c = cena.cli('FINANCEIRO')
    assert c.get(f'/api/v1/impressao/boletim/{cena.a1.id}/pdf').status_code == 403
    assert c.get(f'/api/v1/pautas/turma/{cena.t1.id}/completa').status_code == 403


def test_professor_so_ve_pauta_das_suas_turmas_e_nao_a_gera(cena):
    c = cena.cli('PROFESSOR')
    assert c.get(f'/api/v1/pautas/turma/{cena.t2.id}/completa').status_code == 403
    assert c.get(f'/api/v1/pautas/turma/{cena.t1.id}/completa').status_code != 403
    assert c.post('/api/v1/pautas/gerar', {'turma_id': str(cena.t1.id)}, format='json').status_code == 403


def test_aluno_me_notas_de_aluno_alheio_nao_existe_para_o_professor(cena):
    c = cena.cli('PROFESSOR')
    assert c.get(f'/api/v1/alunos/me/notas/?aluno_id={cena.a2.id}').status_code == 404


def test_totais_financeiros_ocultos_ao_professor_e_ao_dap(cena):
    for papel in ('PROFESSOR', 'DAP'):
        r = cena.cli(papel).get('/api/v1/dashboard/overview')
        dados = r.json().get('data', {})
        assert 'propinasRecebidas' not in dados and dados.get('financeiroOculto') is True
        assert cena.cli(papel).get('/api/v1/pagamentos/stats/').status_code == 403
    dados = cena.cli('SECRETARIA').get('/api/v1/dashboard/overview').json().get('data', {})
    assert 'propinasRecebidas' in dados


def test_professor_nao_ve_dados_pessoais_dos_colegas(cena):
    r = cena.cli('PROFESSOR').get('/api/v1/professores/')
    assert r.status_code == 200
    linhas = r.json()['data']
    for linha in linhas:
        if str(linha['id']) != str(cena.prof.id):
            assert 'nuit' not in linha and 'telefone' not in linha
        else:
            assert 'nuit' in linha


def test_professor_ignora_professor_id_nos_sumarios(cena):
    from apps.notas.models import PlanoAulaSumario
    PlanoAulaSumario.objects.create(escola=cena.escola, turma=cena.t1, disciplina=cena.disc, professor=cena.outro_prof,
                                    data='2026-03-09', numero_aula=1, tema='Tema do colega')
    r = cena.cli('PROFESSOR').get(f'/api/v1/notas/planos-sumarios/?professor_id={cena.outro_prof.id}')
    assert r.status_code == 200
    assert (r.json().get('data') or r.json().get('results') or []) == []
