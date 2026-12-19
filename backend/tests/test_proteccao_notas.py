"""Botão «Proteger notas»: turma com notas não se elimina enquanto a protecção estiver ligada."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import LogAuditoria, Usuario
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.lixeira.models import ItemLixeira
from apps.notas.models import Nota
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

pytestmark = pytest.mark.django_db
URL = '/api/v1/turmas/proteccao-notas/'


@pytest.fixture
def escola():
    plano = Plano.objects.create(nome='PLANO_PROTECCAO', preco=1500, duracao_dias=30)
    return Escola.objects.create(nome='Escola Protecção', nif_cnpj='55443322', email='proteccao@sige.mz',
                                 status='ATIVA', plano=plano, ano_letivo_ativo='2026')


def cliente(escola, role='DIRECTOR_ESCOLA', email='dir@proteccao.mz'):
    c = APIClient()
    c.force_authenticate(Usuario.objects.create_user(email=email, password='Senha-Forte-2026', nome=role,
                                                     role=role, escola=escola))
    return c


def turma_com_nota(escola):
    turma = Turma.objects.create(escola=escola, nome='9ª A', grau_ano='9ª Classe', ano_letivo='2026')
    aluno = Aluno.objects.create(escola=escola, turma=turma, matricula='2026901', nome='Teste', apelido='Protecção',
                                 data_nascimento='2009-05-20', genero='M')
    disciplina = Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT9')
    Nota.objects.create(escola=escola, aluno=aluno, disciplina=disciplina, turma=turma, periodo='1_TRIMESTRE', teste1=14)
    return turma


def test_protegida_de_origem_recusa_eliminar_e_desprotegida_deixa(escola):
    c, turma = cliente(escola), turma_com_nota(escola)
    assert c.get(URL).json()['data'] == {'activa': True, 'pode_alterar': True}

    r = c.delete(f'/api/v1/turmas/{turma.id}/')
    assert r.status_code == 409 and 'protegidas' in r.json()['message']
    assert Turma.objects.filter(id=turma.id).exists() and Nota.objects.count() == 1

    assert c.post(URL, {'activa': False}, format='json').json()['data']['activa'] is False
    assert LogAuditoria.objects.filter(escola=escola, acao='DESPROTEGER_NOTAS').count() == 1
    assert c.delete(f'/api/v1/turmas/{turma.id}/').status_code == 200
    assert not Turma.objects.filter(id=turma.id).exists()


def test_turma_sem_notas_elimina_mesmo_protegida(escola):
    turma = Turma.objects.create(escola=escola, nome='9ª B', grau_ano='9ª Classe', ano_letivo='2026')
    assert cliente(escola).delete(f'/api/v1/turmas/{turma.id}/').status_code == 200


def test_so_a_direccao_altera_e_o_valor_tem_de_ser_claro(escola):
    dap = cliente(escola, 'DAP', 'dap@proteccao.mz')
    assert dap.get(URL).json()['data'] == {'activa': True, 'pode_alterar': False}
    assert dap.post(URL, {'activa': False}, format='json').status_code == 403
    assert cliente(escola).post(URL, {'activa': 'nao'}, format='json').status_code == 400
    escola.refresh_from_db()
    assert escola.proteger_notas_turmas is True


def aluno_de(escola, turma, numero, classe='9ª Classe'):
    return Aluno.objects.create(escola=escola, turma=turma, classe=classe, matricula=f'20268{numero:02d}',
                                nome=f'Teste{numero}', apelido='Restauro', data_nascimento='2009-05-20', genero='M')


def eliminar_e_restaurar(c, turma, entretanto=lambda: None):
    assert c.delete(f'/api/v1/turmas/{turma.id}/').status_code == 200
    entretanto()
    item = ItemLixeira.objects.get(objeto_id=str(turma.id))
    r = c.post(f'/api/v1/lixeira/{item.id}/restaurar/')
    assert r.status_code == 200, r.content
    return r.json()['message']


def test_restaurar_a_turma_volta_a_colocar_os_alunos(escola):
    c = cliente(escola)
    turma = Turma.objects.create(escola=escola, nome='9ª C', grau_ano='9ª Classe', ano_letivo='2026')
    outra = Turma.objects.create(escola=escola, nome='9ª D', grau_ano='9ª Classe', ano_letivo='2026')
    fica, mudou, passou = (aluno_de(escola, turma, n) for n in (1, 2, 3))

    def entretanto():
        Aluno.objects.filter(pk=mudou.pk).update(turma=outra)
        Aluno.objects.filter(pk=passou.pk).update(classe='10ª Classe')

    assert 'turma: 1.' in eliminar_e_restaurar(c, turma, entretanto)
    for a in (fica, mudou, passou):
        a.refresh_from_db()
    assert (fica.turma_id, mudou.turma_id, passou.turma_id) == (turma.id, outra.id, None)
    assert LogAuditoria.objects.filter(objeto_id=str(fica.id), descricao='Turma 9ª C restaurada').count() == 1


def test_eliminar_e_restaurar_duas_vezes_repoe_sempre(escola):
    c = cliente(escola)
    turma = Turma.objects.create(escola=escola, nome='9ª E', grau_ano='9ª Classe', ano_letivo='2026')
    aluno = aluno_de(escola, turma, 4)
    for _ in range(2):
        assert 'turma: 1.' in eliminar_e_restaurar(c, turma)
        aluno.refresh_from_db()
        assert aluno.turma_id == turma.id
