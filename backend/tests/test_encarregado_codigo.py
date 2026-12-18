import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.crm.models import VinculoEncarregado
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from common.utils.codigo_utilizador import codigo_de_entrada


def _escola():
    plano = Plano.objects.create(nome='PLANO_ENC', preco=1500, duracao_dias=30)
    return Escola.objects.create(nome='Escola Enc', nif_cnpj='NIF_ENC', email='enc@sige.mz', status='ATIVA', plano=plano)


def _aluno(escola, turma, **extra):
    base = dict(escola=escola, turma=turma, matricula='x', nome='Joao', apelido='Silva',
                data_nascimento='2009-01-01', genero='M', ano_ingresso='2026')
    base.update(extra)
    return Aluno.objects.create(**base)


@pytest.mark.django_db
def test_codigo_do_encarregado_e_conta_do_portal():
    escola = _escola()
    turma = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
    a = _aluno(escola, turma, pai='Carlos Silva', encarregado_parentesco='PAI')
    a.refresh_from_db()
    assert a.codigo_encarregado == f'EE{codigo_de_entrada(a.matricula)}'
    assert a.nome_responsavel == 'Carlos Silva'
    u = Usuario.objects.get(role='ENCARREGADO', vinculos_educandos__aluno=a)
    assert u.codigo_acesso == a.codigo_encarregado
    assert VinculoEncarregado.objects.filter(usuario=u, aluno=a).count() == 1
    # a conta do aluno continua a ser a do aluno
    assert Usuario.objects.get(role='ALUNO', aluno_id=a.id).codigo_acesso == codigo_de_entrada(a.matricula)
    # grava de novo: sem duplicados
    a.save()
    assert Usuario.objects.filter(role='ENCARREGADO', vinculos_educandos__aluno=a).count() == 1
    # a pesquisa da conta do aluno por aluno_id continua a devolver uma só conta
    assert Usuario.objects.get(aluno_id=a.id).role == 'ALUNO'


@pytest.mark.django_db
def test_encarregado_eu_proprio_e_outro():
    escola = _escola()
    turma = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
    a = _aluno(escola, turma, encarregado_parentesco='PROPRIO', encarregado_profissao='Estudante')
    a.refresh_from_db()
    assert a.nome_responsavel == 'Joao Silva' and a.encarregado_profissao == 'Estudante'
    b = _aluno(escola, turma, nome='Ana', encarregado_parentesco='OUTRO', nome_responsavel='Tia Rosa')
    b.refresh_from_db()
    assert b.nome_responsavel == 'Tia Rosa'
    assert b.codigo_encarregado != a.codigo_encarregado


@pytest.mark.django_db
def test_encarregado_entra_com_o_codigo_e_ve_o_portal_do_educando():
    escola = _escola()
    turma = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
    a = _aluno(escola, turma, mae='Maria Silva', encarregado_parentesco='MAE')
    a.refresh_from_db()
    c = APIClient()
    res = c.post('/api/v1/auth/login/', {'email': a.codigo_encarregado, 'password': a.codigo_encarregado}, format='json')
    assert res.status_code == 200, res.data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
    perfil = c.get('/api/v1/alunos/perfil/me')
    assert perfil.status_code == 200 and perfil.data['data']['id'] == str(a.id)


@pytest.mark.django_db
def test_novos_parentescos_saem_no_boletim_e_o_proprio_fica_trancado():
    from apps.documentos.services.modelos_documento import valores_do_aluno
    escola = _escola()
    turma = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
    for chave, rotulo in (('IRMAO', 'Irmão/Irmã'), ('TIO', 'Tio/Tia'), ('SOBRINHO', 'Sobrinho/Sobrinha'), ('AVO', 'Avô/Avó')):
        a = _aluno(escola, turma, nome=chave, encarregado_parentesco=chave, nome_responsavel='Rosa Silva')
        a.refresh_from_db()
        assert a.nome_responsavel == 'Rosa Silva' and valores_do_aluno(a, escola)['parentesco'] == rotulo
    p = _aluno(escola, turma, nome='Rui', encarregado_parentesco='PROPRIO')
    p.refresh_from_db()
    assert valores_do_aluno(p, escola)['parentesco'] == '----'

    # pela API: o parentesco novo é aceite e, como em «Outro», exige o nome
    u = Usuario.objects.create_user(email='sec.par@sige.mz', password='SchoolPass2026!', role='SECRETARIA', nome='Sec', escola=escola)
    c = APIClient()
    c.force_authenticate(u)
    b = _aluno(escola, turma, nome='Lia')
    url = f'/api/v1/alunos/{b.id}/'
    assert c.patch(url, {'encarregado_parentesco': 'TIO'}, format='json').status_code == 400
    r = c.patch(url, {'encarregado_parentesco': 'TIO', 'nome_responsavel': 'Rosa Silva'}, format='json')
    assert r.status_code == 200, r.data
