import io

import openpyxl
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.notas.models import Nota
from apps.pedagogico.models import DelegadoDisciplina
from apps.professores.models import AlocacaoDocente, Professor
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma


def _logo_png():
    import base64
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (20, 20), (30, 58, 138)).save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


def _cliente(email, senha):
    c = APIClient()
    res = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
    return c


@pytest.mark.django_db
class TestPedagogico:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_PED', preco=2000, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola P', nif_cnpj='NIF_PED_A', email='a@sige.mz', status='ATIVA', plano=plano,
                                            usar_emblema_nacional=False, logo_base64=_logo_png())
        self.outra = Escola.objects.create(nome='Escola Q', nif_cnpj='NIF_PED_B', email='b@sige.mz', status='ATIVA', plano=plano)
        Usuario.objects.create_user(email='dap@sige.mz', password='Dap12345!', role='DAP', escola=self.escola)
        self.prof = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Um', email='p1@sige.mz', especialidade='Matemática')
        self.prof2 = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Dois', email='p2@sige.mz', especialidade='Matemática')
        self.prof_outro = Professor.objects.create(escola=self.outra, nome='Prof', apelido='Tres', email='p3@sige.mz', especialidade='Física')
        for p, s in ((self.prof, 'Prof12345!'), (self.prof2, 'Prof22345!')):
            u = Usuario.objects.get(professor_id=p.id)
            u.set_password(s)
            u.save()
        self.u1 = Usuario.objects.get(professor_id=self.prof.id)
        self.u2 = Usuario.objects.get(professor_id=self.prof2.id)
        self.t1 = Turma.objects.create(escola=self.escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
        self.t2 = Turma.objects.create(escola=self.escola, nome='Turma 2', grau_ano='10ª Classe', ano_letivo='2026')
        self.disc1 = Disciplina.objects.create(escola=self.escola, nome='Matemática', codigo='MAT', classe='10ª Classe', ano_letivo='2026')

    def _dap(self):
        return _cliente('dap@sige.mz', 'Dap12345!')

    def test_regras_validam_e_guardam(self):
        c = self._dap()
        res = c.put('/api/v1/pedagogico/regras/', {
            'tipo': 'APROVACAO', 'classe': '10ª Classe', 'ano_letivo': '2026',
            'config': {'nota_minima_aprovacao': '10', 'peso_frequencia': 60, 'peso_exame': 40}}, format='json')
        assert res.status_code == 200 and res.data['data']['config']['nota_minima_aprovacao'] == 10.0
        # pesos que não somam 100 e nota fora da escala são recusados
        assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'APROVACAO', 'classe': '10ª Classe', 'ano_letivo': '2026',
                     'config': {'peso_frequencia': 60, 'peso_exame': 60}}, format='json').status_code == 400
        assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'TRANSICAO', 'classe': '10ª Classe', 'ano_letivo': '2026',
                     'config': {'nota_minima_transicao': 25}}, format='json').status_code == 400
        # classe sem turmas e júri sem ciclo
        assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'TRANSICAO', 'classe': '9ª Classe', 'ano_letivo': '2026',
                     'config': {'nota_minima_transicao': 10}}, format='json').status_code == 400
        assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'JURI', 'classe': 'X', 'ano_letivo': '2026',
                     'config': {'base_formacao': 'AREA'}}, format='json').status_code == 400
        assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'JURI', 'classe': '1_CICLO', 'ano_letivo': '2026',
                     'config': {'base_formacao': 'AREA'}}, format='json').status_code == 200
        dados = c.get('/api/v1/pedagogico/regras/?ano=2026').data['data']
        assert {r['tipo'] for r in dados['regras']} == {'APROVACAO', 'JURI'}
        # professor lê mas não escreve
        p = _cliente(self.u1.email, 'Prof12345!')
        assert p.get('/api/v1/pedagogico/regras/?ano=2026').status_code == 200
        assert p.put('/api/v1/pedagogico/regras/', {'tipo': 'JURI', 'classe': '1_CICLO', 'config': {}}, format='json').status_code == 403

    def test_nomeacao_aparece_nas_turmas_e_no_painel_do_professor(self):
        c = self._dap()
        res = c.post('/api/v1/pedagogico/coordenadores/director-classe/',
                     {'classe': '10ª Classe', 'ano_letivo': '2026', 'professor_id': str(self.prof.id)}, format='json')
        assert res.status_code == 200 and res.data['turmas_actualizadas'] == 2
        for t in (self.t1, self.t2):
            t.refresh_from_db()
            assert t.director_classe_id == self.prof.id and t.dc_status_homologacao == 'PENDENTE_HOMOLOGACAO'
        assert c.post('/api/v1/pedagogico/coordenadores/director-turma/',
                      {'turma_id': str(self.t1.id), 'professor_id': str(self.prof2.id)}, format='json').status_code == 200
        assert c.post('/api/v1/pedagogico/coordenadores/delegado/',
                      {'disciplina_nome': 'Matemática', 'professor_id': str(self.prof.id), 'ano_letivo': '2026'}, format='json').status_code == 201
        p1 = _cliente(self.u1.email, 'Prof12345!')
        cargos = p1.get('/api/v1/pedagogico/meus-cargos/?ano=2026').data['data']
        assert cargos['directorClasse'] == ['10ª Classe'] and cargos['delegado'] == ['Matemática']
        p2 = _cliente(self.u2.email, 'Prof22345!')
        assert [t['nome'] for t in p2.get('/api/v1/pedagogico/meus-cargos/?ano=2026').data['data']['directorTurma']] == ['Turma 1']
        # só a Direcção Pedagógica nomeia; professor de outra escola não é aceite
        assert p1.post('/api/v1/pedagogico/coordenadores/director-classe/', {'classe': '10ª Classe'}, format='json').status_code == 403
        assert c.post('/api/v1/pedagogico/coordenadores/director-classe/',
                      {'classe': '10ª Classe', 'ano_letivo': '2026', 'professor_id': str(self.prof_outro.id)}, format='json').status_code == 400
        # retirar
        c.post('/api/v1/pedagogico/coordenadores/director-classe/', {'classe': '10ª Classe', 'ano_letivo': '2026', 'professor_id': None}, format='json')
        self.t1.refresh_from_db()
        assert self.t1.director_classe_id is None

    def _notas(self, prof, turma, valores):
        AlocacaoDocente.objects.get_or_create(escola=self.escola, professor=prof, disciplina=self.disc1, turma=turma)
        for i, (g, nota) in enumerate(valores):
            a = Aluno.objects.create(escola=self.escola, turma=turma, matricula='x', nome=f'Aluno{turma.nome}{i}',
                                     data_nascimento='2010-01-01', genero=g, ano_ingresso='2026')
            Nota.objects.create(escola=self.escola, aluno=a, disciplina=self.disc1, turma=turma, periodo='1_TRIMESTRE',
                                teste1=nota, teste2=nota, avaliacao_trimestral=nota, media_final=nota)

    def test_estatisticas_professor_delegado_e_classe(self):
        self._notas(self.prof, self.t1, [('M', 12), ('F', 8), ('F', 15)])
        self._notas(self.prof2, self.t2, [('M', 6), ('M', 14)])
        c = self._dap()
        c.post('/api/v1/pedagogico/coordenadores/delegado/',
               {'disciplina_nome': 'Matemática', 'professor_id': str(self.prof.id), 'ano_letivo': '2026'}, format='json')
        c.post('/api/v1/pedagogico/coordenadores/director-classe/',
               {'classe': '10ª Classe', 'ano_letivo': '2026', 'professor_id': str(self.prof2.id)}, format='json')

        p1 = _cliente(self.u1.email, 'Prof12345!')
        bloco = p1.get('/api/v1/pedagogico/estatisticas/professor/?ano=2026').data['data']['disciplinas'][0]
        t = bloco['linhas'][0]['trimestres']['1']
        assert bloco['disciplina'] == 'Matemática'
        assert t['avaliados']['total'] == 3 and t['positivas']['total'] == 2 and t['negativas']['total'] == 1
        assert t['avaliados'] == {'h': 1, 'm': 2, 'total': 3}

        # Delegado vê todos os professores da disciplina; outro professor não
        res = p1.get('/api/v1/pedagogico/estatisticas/delegado/?disciplina=Matemática&ano=2026')
        assert res.status_code == 200 and len(res.data['data']['professores']) == 2
        p2 = _cliente(self.u2.email, 'Prof22345!')
        assert p2.get('/api/v1/pedagogico/estatisticas/delegado/?disciplina=Matemática&ano=2026').status_code == 403

        # Director de Classe vê o mapa da sua classe; Delegado não
        assert p2.get('/api/v1/pedagogico/estatisticas/classe/?classe=10ª Classe&ano=2026').status_code == 200
        assert p1.get('/api/v1/pedagogico/estatisticas/classe/?classe=10ª Classe&ano=2026').status_code == 403

    def test_exportacao_pdf_e_excel(self):
        self._notas(self.prof, self.t1, [('M', 12), ('F', 8)])
        c = self._dap()
        c.post('/api/v1/pedagogico/coordenadores/delegado/',
               {'disciplina_nome': 'Matemática', 'professor_id': str(self.prof.id), 'ano_letivo': '2026'}, format='json')
        res = c.get('/api/v1/pedagogico/estatisticas/delegado/?disciplina=Matemática&ano=2026&formato=xlsx&carimbo=nao')
        assert res.status_code == 200
        ws = openpyxl.load_workbook(io.BytesIO(res.content)).worksheets[0]
        textos = [str(x.value) for row in ws.iter_rows() for x in row if x.value is not None]
        assert 'Prof Um' in textos
        res = c.get('/api/v1/pedagogico/estatisticas/classe/?classe=10ª Classe&ano=2026&formato=pdf&carimbo=nao')
        assert res.status_code == 200 and res.content[:4] == b'%PDF'
        res = c.get('/api/v1/pedagogico/estatisticas/classe/?classe=10ª Classe&ano=2026&formato=xlsx&carimbo=nao')
        assert res.status_code == 200 and res.content[:2] == b'PK'
        res = c.get('/api/v1/pedagogico/estatisticas/delegado/?disciplina=Matemática&ano=2026&formato=pdf&trimestre=1&carimbo=sim')
        assert res.status_code == 200 and res.content[:4] == b'%PDF'

    def test_delegado_unico_por_disciplina_e_isolamento(self):
        c = self._dap()
        base = {'disciplina_nome': 'Matemática', 'ano_letivo': '2026'}
        c.post('/api/v1/pedagogico/coordenadores/delegado/', {**base, 'professor_id': str(self.prof.id)}, format='json')
        c.post('/api/v1/pedagogico/coordenadores/delegado/', {**base, 'professor_id': str(self.prof2.id)}, format='json')
        assert DelegadoDisciplina.objects.filter(escola=self.escola).count() == 1
        assert DelegadoDisciplina.objects.get(escola=self.escola).professor_id == self.prof2.id
        assert c.post('/api/v1/pedagogico/coordenadores/delegado/', {**base, 'disciplina_nome': 'Inexistente',
                      'professor_id': str(self.prof.id)}, format='json').status_code == 400


    def test_exportar_lista_dos_nomeados_em_pdf_e_excel(self):
        c = self._dap()
        c.post('/api/v1/pedagogico/coordenadores/director-classe/', {'classe': '10ª Classe', 'ano_letivo': '2026', 'professor_id': str(self.prof.id)}, format='json')
        c.post('/api/v1/pedagogico/coordenadores/director-turma/', {'turma_id': str(self.t1.id), 'professor_id': str(self.prof2.id)}, format='json')
        c.post('/api/v1/pedagogico/coordenadores/delegado/', {'disciplina_nome': 'Matemática', 'professor_id': str(self.prof.id), 'ano_letivo': '2026'}, format='json')
        base = '/api/v1/pedagogico/coordenadores/exportar/?ano=2026&carimbo=nao&tipo='
        for tipo in ('DC', 'DT', 'DD'):
            r = c.get(base + tipo + '&formato=pdf')
            assert r.status_code == 200 and r.content[:4] == b'%PDF', tipo
        r = c.get(base + 'DT&formato=xlsx')
        assert r.status_code == 200
        ws = openpyxl.load_workbook(io.BytesIO(r.content)).worksheets[0]
        textos = [str(x.value) for row in ws.iter_rows() for x in row if x.value is not None]
        assert 'Prof Dois' in textos and 'Turma 2' not in textos   # só as turmas com Director de Turma nomeado
        assert _cliente(self.u1.email, 'Prof12345!').get(base + 'DC&formato=pdf').status_code == 403


@pytest.mark.django_db
def test_juris_base_de_formacao_por_regra_e_por_escolha_explicita():
    from apps.notas.models import JuriExame
    plano = Plano.objects.create(nome='PLANO_JURI', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola J', nif_cnpj='NIF_JURI', email='j@sige.mz', status='ATIVA', plano=plano,
                                   ano_letivo_ativo='2026')
    Usuario.objects.create_user(email='dirj@sige.mz', password='Dir12345!', role='ADMIN_ESCOLA', escola=escola)
    t1 = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026', area='Secção A')
    t2 = Turma.objects.create(escola=escola, nome='Turma 2', grau_ano='10ª Classe', ano_letivo='2026', area='Secção B')
    mat = Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT-10', ano_letivo='2026', tem_exame=True)
    for t, n in ((t1, 3), (t2, 2)):
        for i in range(n):
            a = Aluno.objects.create(escola=escola, turma=t, matricula='x', nome=f'Aluno{t.nome}{i}',
                                     data_nascimento='2009-01-01', genero='M', ano_ingresso='2026')
            Nota.objects.create(escola=escola, aluno=a, disciplina=mat, turma=t, periodo='1_TRIMESTRE', media_final=12,
                                resultado='Aprovado')
    c = _cliente('dirj@sige.mz', 'Dir12345!')
    assert c.post('/api/v1/notas/calendario-exames/', {'ano_letivo': '2026', 'classe': '10ª Classe', 'itens': [
        {'disciplina': 'Matemática', 'epoca': 1, 'data': '2026-11-20', 'periodo': 'MANHA', 'hora_inicio': '08:00',
         'duracao_minutos': 120}]}, format='json').status_code == 200
    formar = {'ano_letivo': '2026', 'epoca': 1, 'max_alunos': 50}
    assert c.post('/api/v1/notas/juris-exame/formar/', formar, format='json').status_code == 200
    juris = list(JuriExame.objects.filter(escola=escola).order_by('numero'))
    # a 10.ª classe é do 2.º ciclo: por omissão os júris formam-se por disciplina (classe inteira)
    assert len(juris) == 1 and juris[0].area == '' and juris[0].alunos_juri.count() == 5
    # escolha explícita da base na formação: Área/Secção
    assert c.post('/api/v1/notas/juris-exame/formar/', {**formar, 'base_formacao': 'AREA'}, format='json').status_code == 200
    juris = list(JuriExame.objects.filter(escola=escola).order_by('numero'))
    assert [(j.numero, j.area, j.alunos_juri.count()) for j in juris] == [(1, 'Secção A', 3), (2, 'Secção B', 2)]
    # a escola define a base do 2.º ciclo (regra) e a formação sem escolha segue a regra
    assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'JURI', 'classe': '2_CICLO', 'ano_letivo': '2026',
                 'config': {'base_formacao': 'TURMA'}}, format='json').status_code == 200
    assert c.post('/api/v1/notas/juris-exame/formar/', formar, format='json').status_code == 200
    juris = list(JuriExame.objects.filter(escola=escola).order_by('numero'))
    assert [(j.numero, j.area, j.alunos_juri.count()) for j in juris] == [(1, 'Turma 1', 3), (2, 'Turma 2', 2)]
    # só os ciclos das classes da escola são oferecidos
    dados = c.get('/api/v1/pedagogico/regras/?ano=2026').json()['data']
    assert list(dados['ciclos']) == ['2_CICLO']

@pytest.mark.django_db
def test_juris_so_com_alunos_admitidos_segundo_a_regra_de_admissao():
    from apps.notas.models import JuriExame
    plano = Plano.objects.create(nome='PLANO_ADM', preco=2000, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola A', nif_cnpj='NIF_ADM', email='a@sige.mz', status='ATIVA', plano=plano,
                                   ano_letivo_ativo='2026')
    Usuario.objects.create_user(email='dira@sige.mz', password='Dir12345!', role='ADMIN_ESCOLA', escola=escola)
    t = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026', area='Secção A')
    mat = Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT-10', ano_letivo='2026', tem_exame=True)
    for nome, media in (('Admitido', 14), ('Fraco', 12)):
        a = Aluno.objects.create(escola=escola, turma=t, matricula='x', nome=nome, data_nascimento='2009-01-01',
                                 genero='M', ano_ingresso='2026')
        Nota.objects.create(escola=escola, aluno=a, disciplina=mat, turma=t, periodo='1_TRIMESTRE', media_final=media,
                            resultado='Aprovado')
    c = _cliente('dira@sige.mz', 'Dir12345!')
    assert c.post('/api/v1/notas/calendario-exames/', {'ano_letivo': '2026', 'classe': '10ª Classe', 'itens': [
        {'disciplina': 'Matemática', 'epoca': 1, 'data': '2026-11-20', 'periodo': 'MANHA', 'hora_inicio': '08:00',
         'duracao_minutos': 120}]}, format='json').status_code == 200
    formar = {'ano_letivo': '2026', 'epoca': 1, 'max_alunos': 50}
    assert c.post('/api/v1/notas/juris-exame/formar/', formar, format='json').status_code == 200
    assert JuriExame.objects.get(escola=escola).alunos_juri.count() == 2
    # a escola exige média de frequência mínima de 13: só o aluno com 14 é admitido
    assert c.put('/api/v1/pedagogico/regras/', {'tipo': 'ADMISSAO_EXAME', 'classe': '10ª Classe', 'ano_letivo': '2026',
                 'config': {'nota_minima_frequencia': 13}}, format='json').status_code == 200
    assert c.post('/api/v1/notas/juris-exame/formar/', formar, format='json').status_code == 200
    juri = JuriExame.objects.get(escola=escola)
    assert [x.aluno.nome for x in juri.alunos_juri.all()] == ['Admitido']