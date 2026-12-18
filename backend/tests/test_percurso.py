"""Fase 1 (aptidão ao certificado) e Fase 2 (matrícula por ano lectivo e resultado da classe)."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.certificados.models import Certificado
from apps.percurso import aptidao, config
from apps.percurso.models import Matricula, ResultadoClasse, ResultadoDisciplina
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

PLANO = [{'nome': 'Português', 'codigo': 'POR'}, {'nome': 'Matemática', 'codigo': 'MAT'}, {'nome': 'Física', 'codigo': 'FIS'}]


@pytest.fixture(autouse=True)
def _plano_curricular(monkeypatch):
    monkeypatch.setattr('apps.documentos.views.obter_disciplinas_plano_curricular', lambda aluno, escola: list(PLANO))


@pytest.fixture
def escola(db):
    plano = Plano.objects.create(nome='PLANO_PERCURSO', preco=1500, duracao_dias=30)
    return Escola.objects.create(
        nome='Escola Percurso', nif_cnpj='99887711', email='percurso@sige.mz', status='ATIVA', plano=plano,
        ano_letivo_ativo='2026',
        config_classes_exames={'8ª Classe': False, '9ª Classe': False, '10ª Classe': True, '11ª Classe': False, '12ª Classe': True},
    )


def cliente(escola, role='CHEFE_SECRETARIA', email='sec@percurso.mz'):
    u = Usuario.objects.create_user(email=email, password='TestPassword123!', role=role, escola=escola)
    c = APIClient()
    c.force_authenticate(u)
    return c


def aluno_em(escola, classe, turma_nome='A', numero=1, capacidade=40):
    turma, _ = Turma.objects.get_or_create(escola=escola, nome=f'{classe} {turma_nome}', grau_ano=classe,
                                           ano_letivo='2026', defaults={'capacidade_maxima': capacidade})
    return Aluno.objects.create(escola=escola, turma=turma, matricula=f'20269{numero:02d}', nome=f'Teste{numero}',
                                apelido='Percurso', data_nascimento='2009-05-20', genero='M')


def aprovar(escola, aluno, classe, anos, situacao='APROVADO'):
    for d, ano in anos.items():
        ResultadoDisciplina.objects.create(escola=escola, aluno=aluno, disciplina_nome=d, classe=classe,
                                           ano_lectivo=ano, nota=14, situacao=situacao, tipo_avaliacao='EXAME',
                                           documento='Pauta')


class TestAptidao:
    @pytest.mark.parametrize('anos,conclusao', [
        ({'Português': '2025', 'Matemática': '2025', 'Física': '2025'}, '2025'),   # exemplo A
        ({'Português': '2024', 'Matemática': '2025', 'Física': '2025'}, '2025'),   # exemplo B
    ])
    def test_as_duas_situacoes(self, escola, anos, conclusao):
        a = aluno_em(escola, '10ª Classe')
        aprovar(escola, a, '10ª Classe', anos)
        r = aptidao.avaliar(a, escola)
        assert (r['estado'], r['ano_conclusao']) == ('DISPONIVEL', conclusao)

    def test_exemplo_c_falta_fisica(self, escola):
        a = aluno_em(escola, '10ª Classe')
        aprovar(escola, a, '10ª Classe', {'Português': '2025', 'Matemática': '2025'})
        r = aptidao.avaliar(a, escola)
        assert r['estado'] == 'BLOQUEADO' and [f['disciplina'] for f in r['em_falta']] == ['Física']
        assert 'pendentes' in r['motivo']

    def test_ciclo_exige_cada_classe_ou_so_a_terminal(self, escola):
        config.guardar(escola, [{'classe': c, 'ciclo': '2º Ciclo', 'fecha_ciclo': c == '12ª Classe'}
                                for c in ('11ª Classe', '12ª Classe')], None)
        a = aluno_em(escola, '12ª Classe')
        aprovar(escola, a, '12ª Classe', {'Português': '2026', 'Matemática': '2026', 'Física': '2026'})
        r = aptidao.avaliar(a, escola)
        assert r['classes_do_ciclo'] == ['11ª Classe', '12ª Classe'] and len(r['em_falta']) == 3
        config.guardar(escola, [], {'exigir': 'CLASSE_TERMINAL'})
        assert aptidao.avaliar(a, escola)['estado'] == 'DISPONIVEL'

    def test_guardar_configuracao_mantem_as_outras_chaves(self, escola):
        escola.config_percurso = {'planos': {'duracao_min': 40}}
        escola.save()
        config.guardar(escola, [], {'criterio': 'NOTA_MAIS_ALTA'})
        assert escola.config_percurso['planos'] == {'duracao_min': 40}


class TestCertificadoApi:
    def test_emissao_numero_instantaneo_e_anulacao(self, escola):
        c = cliente(escola)
        a = aluno_em(escola, '10ª Classe')
        aprovar(escola, a, '10ª Classe', {'Português': '2024', 'Matemática': '2025', 'Física': '2025'})
        estado = c.get(f'/api/v1/certificados/aptidao/{a.id}/').data['data']
        assert estado['estado'] == 'DISPONIVEL' and estado['pode_emitir']
        r = c.post('/api/v1/certificados/', {'aluno': str(a.id), 'tipo': 'CONCLUSAO'}, format='json')
        assert r.status_code == 201, r.data
        cert = Certificado.objects.get(aluno=a)
        assert (cert.numero, cert.ano_conclusao) == (1, '2025')
        # 2.ª via: mesmo registo e mesmas notas, mesmo que o histórico mude depois
        ResultadoDisciplina.objects.filter(aluno=a).update(nota=19)
        assert c.get(f'/api/v1/impressao/certificado/{a.id}/pdf?carimbo=nao').status_code == 200
        assert Certificado.objects.filter(aluno=a).count() == 1
        payload = c.get(f'/api/v1/impressao/certificado/{a.id}?carimbo=nao')
        assert payload.status_code == 200 and "'19'" not in str(payload.data)
        r = c.post(f'/api/v1/certificados/{cert.id}/anular/', {'motivo': 'Lançamento errado'}, format='json')
        assert r.status_code == 200, r.data
        assert APIClient().get(f'/api/v1/certificados/verificar/{cert.codigo_autenticidade}/').status_code == 410

    def test_professor_nao_emite(self, escola):
        a = aluno_em(escola, '10ª Classe')
        aprovar(escola, a, '10ª Classe', {'Português': '2025', 'Matemática': '2025', 'Física': '2025'})
        r = cliente(escola, 'PROFESSOR', 'prof@percurso.mz').post(
            '/api/v1/certificados/', {'aluno': str(a.id), 'tipo': 'CONCLUSAO'}, format='json')
        assert r.status_code == 403 and not Certificado.objects.exists()


class TestRenovacaoEResultado:
    def renovar(self, c, a):
        return c.post(f'/api/v1/percurso/alunos/{a.id}/renovar/')

    def resultado(self, c, a, valor, ano=None):
        return c.post(f'/api/v1/percurso/alunos/{a.id}/resultado/', {'resultado': valor, 'ano_lectivo': ano}, format='json')

    def test_provisoria_passa_a_definitiva_e_correccao_nao_apaga(self, escola):
        c = cliente(escola)
        a = aluno_em(escola, '8ª Classe')
        r = self.renovar(c, a)
        assert r.status_code == 201 and (r.data['data']['classe'], r.data['data']['tipo']) == ('9ª Classe', 'PROVISORIA')
        assert self.renovar(c, a).status_code == 200                                  # idempotente
        r = self.resultado(c, a, 'TRANSITA').data['data']
        assert r['matricula_seguinte']['tipo'] == 'DEFINITIVA'
        assert self.resultado(c, a, 'TRANSITA').data['data']['repetido'] is True
        r = self.resultado(c, a, 'NAO_TRANSITA').data['data']                          # correcção
        assert r['corrigido'] and r['matricula_seguinte']['classe'] == '8ª Classe'
        assert ResultadoClasse.objects.filter(substituido=True).count() == 1
        assert Matricula.objects.filter(aluno=a, ano_lectivo='2027', estado='SUBSTITUIDA').count() == 1
        assert Matricula.objects.filter(aluno=a, ano_lectivo='2027', estado='ACTIVA').count() == 1
        h = c.get(f'/api/v1/percurso/historico/?codigo={a.matricula}').data['data']
        assert h['aluno']['codigo'] == a.matricula and len(h['anos']) == 3

    def test_classe_de_exame_so_renova_depois_do_resultado(self, escola):
        c = cliente(escola)
        a = aluno_em(escola, '10ª Classe')
        assert self.renovar(c, a).status_code == 409
        assert self.resultado(c, a, 'TRANSITA').status_code == 409                    # o rótulo é Aprovado/Reprovado
        r = self.resultado(c, a, 'APROVADO').data['data']
        assert r['matricula_seguinte']['classe'] == '11ª Classe' and r['certificado']['estado'] == 'BLOQUEADO'
        assert self.renovar(c, a).status_code == 200

    def test_fim_do_percurso_e_concluinte(self, escola):
        c = cliente(escola)
        a = aluno_em(escola, '12ª Classe')
        r = self.resultado(c, a, 'APROVADO').data['data']
        assert r['matricula_seguinte'] is None and any('Concluinte' in x for x in r['alertas'])
        assert c.get(f'/api/v1/percurso/historico/?aluno={a.id}').data['data']['aluno']['situacao'] == 'Concluinte'

    def test_pendentes_turma_e_vagas(self, escola):
        c = cliente(escola)
        a, b = aluno_em(escola, '8ª Classe', numero=1), aluno_em(escola, '8ª Classe', numero=2)
        assert c.get('/api/v1/percurso/pendentes/').data['data']['total'] == 2
        for x in (a, b):
            self.resultado(c, x, 'TRANSITA')
            self.renovar(c, x)
        assert c.get('/api/v1/percurso/pendentes/').data['data']['total'] == 0
        turma = Turma.objects.create(escola=escola, nome='9ª A', grau_ano='9ª Classe', ano_letivo='2027', capacidade_maxima=1)
        ids = [str(Matricula.objects.get(aluno=x, ano_lectivo='2027').id) for x in (a, b)]
        assert c.post(f'/api/v1/percurso/matriculas/{ids[0]}/turma/', {'turma_id': str(turma.id)}).status_code == 200
        assert c.post(f'/api/v1/percurso/matriculas/{ids[1]}/turma/', {'turma_id': str(turma.id)}).status_code == 409
        a.refresh_from_db()
        assert a.turma.grau_ano == '8ª Classe'                  # o ano em curso não muda ao preparar o seguinte
        v = {x['classe']: x for x in c.get('/api/v1/percurso/vagas/?ano=2027').data['data']['classes']}
        assert v['9ª Classe']['definitivas'] == 2

    def test_outra_escola_e_perfis_sem_acesso(self, escola):
        a = aluno_em(escola, '8ª Classe')
        outra = Escola.objects.create(nome='Outra', nif_cnpj='11', email='outra@sige.mz', status='ATIVA',
                                      plano=escola.plano, ano_letivo_ativo='2026')
        assert self.renovar(cliente(outra, email='sec@outra.mz'), a).status_code == 404
        assert self.renovar(cliente(escola, 'PROFESSOR', 'p@percurso.mz'), a).status_code == 403
        assert cliente(escola, 'FINANCEIRO', 'f@percurso.mz').get('/api/v1/percurso/pendentes/').status_code == 403
