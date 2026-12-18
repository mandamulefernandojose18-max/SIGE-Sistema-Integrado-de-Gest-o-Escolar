"""Secção / Área do aluno: nunca adivinhada, obrigatória quando a classe tem áreas, com histórico e reposição."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.inscricao import cursa, disciplinas_do_plano
from apps.alunos.models import Aluno
from apps.disciplinas.models import AreaSeccao, AreaSeccaoDisciplina, Disciplina
from apps.tenants.models import Escola
from apps.turmas.models import Turma

URL = '/api/v1/alunos'
BIO, GEO = 'Ciências com Biologia', 'Ciências com Geografia'


@pytest.fixture
def ambiente(db):
    escola = Escola.objects.create(nome='Escola Sec', nif_cnpj='NIF_SEC', email='sec@sige.mz', status='ATIVA',
                                   config_classes_exames={'10ª Classe': False, '11ª Classe': False, '9ª Classe': False})
    u = Usuario.objects.create_user(email='sec.area@sige.mz', password='SchoolPass2026!', role='SECRETARIA',
                                    nome='Secretaria', escola=escola)
    c = APIClient()
    c.force_login(u)        # sessão (cookies): o histórico lê o autor do pedido
    c.force_authenticate(u)
    disc = {n: Disciplina.objects.create(escola=escola, nome=n, codigo=n[:3].upper(), classe='11ª Classe')
            for n in ('Português', 'Biologia', 'Geografia')}
    for nome, proprias in ((BIO, ['Português', 'Biologia']), (GEO, ['Português', 'Geografia'])):
        area = AreaSeccao.objects.create(escola=escola, classe='11ª Classe', nome=nome)
        for d in proprias:
            AreaSeccaoDisciplina.objects.create(escola=escola, area=area, disciplina=disc[d])
    unica = AreaSeccao.objects.create(escola=escola, classe='10ª Classe', nome='Ciências Gerais')
    return escola, c, disc, unica


def _aluno(escola, classe='11ª Classe', **extra):
    return Aluno.objects.create(escola=escola, nome=extra.pop('nome', 'Ana'), apelido='Cossa', genero='F',
                                data_nascimento='2009-01-01', ano_ingresso='2026', classe=classe,
                                matricula=extra.pop('matricula', 'x'), **extra)


def test_so_preenche_quando_ha_uma_unica_resposta(ambiente):
    escola = ambiente[0]
    assert _aluno(escola, matricula='a').area == ''                          # duas áreas: por definir
    assert _aluno(escola, '10ª Classe', matricula='b').area == 'Ciências Gerais'   # uma só
    assert _aluno(escola, '9ª Classe', matricula='c').area == 'Ensino Geral'       # sem áreas
    turma = Turma.objects.create(escola=escola, nome='T1', grau_ano='11ª Classe', ano_letivo='2026', area=GEO)
    assert _aluno(escola, turma=turma, matricula='d').area == GEO            # a da turma


def test_area_obrigatoria_na_matricula_e_na_edicao(ambiente):
    escola, c = ambiente[0], ambiente[1]
    corpo = {'nome': 'Rui', 'apelido': 'Langa', 'genero': 'M', 'data_nascimento': '2009-01-01', 'classe': '11ª Classe'}
    r = c.post(URL, corpo, format='json')
    assert r.status_code == 400 and 'area' in str(r.data), r.data
    r = c.post(URL, {**corpo, 'area': BIO}, format='json')
    assert r.status_code == 201, r.data
    antigo = _aluno(escola, matricula='velho')
    r = c.put(f'{URL}/{antigo.id}', {'classe': '11ª Classe', 'area': '', 'nome': 'Ana'}, format='json')
    assert r.status_code == 400, r.data
    r = c.put(f'{URL}/{antigo.id}', {'classe': '11ª Classe', 'area': GEO}, format='json')
    assert r.status_code == 200 and r.data['data']['area'] == GEO, r.data


def test_sem_area_frequenta_so_as_disciplinas_comuns(ambiente):
    escola, _, disc, _ = ambiente
    aluno = _aluno(escola)
    assert [d.nome for d in disciplinas_do_plano(escola, '11ª Classe', '')] == ['Português']
    assert cursa(aluno, disc['Português'])
    assert not cursa(aluno, disc['Biologia']) and not cursa(aluno, disc['Geografia'])
    aluno.area = BIO
    aluno.save()
    assert cursa(aluno, disc['Biologia'])


def test_pendentes_atribuir_confirmar_historico_e_repor(ambiente):
    escola, c = ambiente[0], ambiente[1]
    sem = _aluno(escola, matricula='s', nome='Sem')
    duvida = _aluno(escola, matricula='d', nome='Duvida', area=GEO)       # pode ter sido o sistema antigo
    d = c.get(f'{URL}/area-pendentes').data['data']
    assert [a['id'] for a in d['sem_area']] == [str(sem.id)]
    assert [a['id'] for a in d['suspeitos']] == [str(duvida.id)]
    assert sorted(d['areas']['11ª Classe']) == [BIO, GEO]

    r = c.post(f'{URL}/atribuir-area', {'aluno_ids': [str(sem.id)], 'area': 'Inventada'}, format='json')
    assert r.status_code == 400, r.data
    r = c.post(f'{URL}/atribuir-area', {'aluno_ids': [str(sem.id)], 'area': BIO}, format='json')
    assert r.status_code == 200, r.data
    assert c.post(f'{URL}/confirmar-area', {'aluno_ids': [str(duvida.id)]}, format='json').status_code == 200
    d = c.get(f'{URL}/area-pendentes').data['data']
    assert d['sem_area'] == [] and d['suspeitos'] == []

    h = c.get(f'{URL}/{sem.id}/historico-colocacao').data['data']
    mudanca = next(x for x in h if not x['confirmacao'])
    assert mudanca['quem'] == 'Secretaria' and mudanca['depois']['area'] == BIO and mudanca['antes']['area'] == ''
    assert c.post(f'{URL}/{sem.id}/repor-colocacao', {'registo_id': mudanca['id']}, format='json').status_code == 200
    sem.refresh_from_db()
    assert sem.area == ''


def test_eliminar_turma_fica_registado_e_outra_escola_nao_ve(ambiente):
    escola, c = ambiente[0], ambiente[1]
    turma = Turma.objects.create(escola=escola, nome='T9', grau_ano='9ª Classe', ano_letivo='2026')
    aluno = _aluno(escola, '9ª Classe', turma=turma)
    turma.delete()
    h = c.get(f'{URL}/{aluno.id}/historico-colocacao').data['data']
    assert h and h[0]['antes']['turma'] == 'T9' and h[0]['depois']['turma'] == ''

    outra = Escola.objects.create(nome='Outra', nif_cnpj='NIF_O', email='o@sige.mz', status='ATIVA')
    alheio = _aluno(outra, '9ª Classe', matricula='z')
    assert c.get(f'{URL}/{alheio.id}/historico-colocacao').status_code == 404
    r = c.post(f'{URL}/atribuir-area', {'aluno_ids': [str(alheio.id)], 'area': BIO}, format='json')
    assert r.status_code == 400, r.data
