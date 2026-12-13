import datetime

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.disciplinas.models import Disciplina
from apps.documentos.models import CalendarioEscolar
from apps.professores.models import Professor
from apps.tenants.models import Escola, Plano
from apps.turmas.models import HorarioEscolar, Turma

API = '/api/v1/pedagogico/homologacao/'


def _cliente(email, senha):
    c = APIClient()
    res = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
    return c


@pytest.mark.django_db
class TestHomologacao:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_HOM', preco=2000, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola H', nif_cnpj='NIF_HOM_A', email='a@sige.mz', status='ATIVA', plano=plano)
        self.outra = Escola.objects.create(nome='Escola I', nif_cnpj='NIF_HOM_B', email='b@sige.mz', status='ATIVA', plano=plano)
        Usuario.objects.create_user(email='dap@sige.mz', password='Dap12345!', role='DAP', escola=self.escola)
        Usuario.objects.create_user(email='dir@sige.mz', password='Dir12345!', role='DIRECTOR_ESCOLA', escola=self.escola)
        Usuario.objects.create_user(email='dir2@sige.mz', password='Dir12345!', role='DIRECTOR_ESCOLA', escola=self.outra)
        self.prof = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Um', email='p1@sige.mz', especialidade='Mat')
        self.t1 = Turma.objects.create(escola=self.escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
        self.t2 = Turma.objects.create(escola=self.escola, nome='Turma 2', grau_ano='10ª Classe', ano_letivo='2026')
        self.dap = _cliente('dap@sige.mz', 'Dap12345!')
        self.dir = _cliente('dir@sige.mz', 'Dir12345!')

    def _tipos(self):
        d = self.dir.get(API).data['data']
        return d['total'], [(i['sector'], i['tipo']) for s in d['sectores'] for i in s['itens']]

    def test_nomeacoes_reflectem_se_sozinhas_e_so_o_director_homologa(self):
        assert self._tipos() == (0, [])
        self.dap.post('/api/v1/pedagogico/coordenadores/director-classe/', {'classe': '10ª Classe', 'ano_letivo': '2026', 'professor_id': str(self.prof.id)}, format='json')
        self.dap.post('/api/v1/pedagogico/coordenadores/director-turma/', {'turma_id': str(self.t1.id), 'professor_id': str(self.prof.id)}, format='json')
        total, itens = self._tipos()
        assert total == 2 and set(itens) == {('PEDAGOGICO', 'DIRECTOR_CLASSE'), ('PEDAGOGICO', 'DIRECTOR_TURMA')}
        # o DAP nomeia mas não homologa nem vê a lista
        assert self.dap.get(API).status_code == 403
        assert self.dap.post(API + 'director-turma/', {'turma_id': str(self.t1.id), 'decisao': 'HOMOLOGAR'}, format='json').status_code == 403
        assert self.dir.post(API + 'director-classe/', {'classe': '10ª Classe', 'ano_letivo': '2026', 'decisao': 'HOMOLOGAR'}, format='json').status_code == 200
        assert self.dir.post(API + 'director-turma/', {'turma_id': str(self.t1.id), 'decisao': 'HOMOLOGAR'}, format='json').status_code == 200
        for t in (self.t1, self.t2):
            t.refresh_from_db()
        assert self.t1.dc_status_homologacao == 'HOMOLOGADO' and self.t2.dc_status_homologacao == 'HOMOLOGADO'
        assert self.t1.codigo_director_classe and self.t1.codigo_director_turma and self.t1.dt_homologado_por
        assert self._tipos()[0] == 0
        # sem pendente já não há o que homologar
        assert self.dir.post(API + 'director-turma/', {'turma_id': str(self.t1.id), 'decisao': 'HOMOLOGAR'}, format='json').status_code == 404

    def test_rejeitar_nomeacao_retira_o_director(self):
        self.dap.post('/api/v1/pedagogico/coordenadores/director-turma/', {'turma_id': str(self.t1.id), 'professor_id': str(self.prof.id)}, format='json')
        assert self.dir.post(API + 'director-turma/', {'turma_id': str(self.t1.id), 'decisao': 'REJEITAR'}, format='json').status_code == 200
        self.t1.refresh_from_db()
        assert self.t1.director_turma_id is None and self.t1.dt_status_homologacao == 'NAO_DEFINIDO'

    def test_calendario_e_horarios(self):
        user = Usuario.objects.get(email='dap@sige.mz')
        ev = CalendarioEscolar.objects.create(escola=self.escola, titulo='Teste de Matemática', tipo='AVALIACAO_TESTE',
                                              data_inicio=datetime.date(2026, 11, 20), status_aprovacao='PROPOSTO_DAP', criado_por=user)
        disc = Disciplina.objects.create(escola=self.escola, nome='Matemática', codigo='MAT', classe='10ª Classe', ano_letivo='2026')
        h = HorarioEscolar.objects.create(escola=self.escola, turma=self.t1, disciplina=disc, professor=self.prof, dia_semana=1, tempo=1,
                                          hora_inicio='08:00', hora_fim='08:45', status_aprovacao='RASCUNHO', elaborado_por=user)
        total, itens = self._tipos()
        assert total == 2 and set(itens) == {('PEDAGOGICO', 'CALENDARIO'), ('PEDAGOGICO', 'HORARIO')}
        assert self.dir.post(API + 'calendario/', {'id': str(ev.id), 'decisao': 'HOMOLOGAR'}, format='json').status_code == 200
        assert self.dir.post(API + 'horarios/', {'turma_id': str(self.t1.id), 'decisao': 'HOMOLOGAR'}, format='json').status_code == 200
        ev.refresh_from_db()
        h.refresh_from_db()
        assert ev.status_aprovacao == 'APROVADO_DIRECTOR' and h.status_aprovacao == 'APROVADO'
        assert self._tipos()[0] == 0

    def test_delegados_e_lote(self):
        outro = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Dois', email='p2@sige.mz', especialidade='Mat')
        Disciplina.objects.create(escola=self.escola, nome='Matemática', codigo='MAT', classe='10ª Classe', ano_letivo='2026')
        Disciplina.objects.create(escola=self.escola, nome='Física', codigo='FIS', classe='10ª Classe', ano_letivo='2026')
        for nome, p in (('Matemática', self.prof), ('Física', outro)):
            assert self.dap.post('/api/v1/pedagogico/coordenadores/delegado/', {'disciplina_nome': nome, 'professor_id': str(p.id), 'ano_letivo': '2026'}, format='json').status_code == 201
        total, itens = self._tipos()
        assert total == 2 and itens == [('PEDAGOGICO', 'DELEGADO')] * 2
        d = self.dir.get(API).data['data']['sectores'][0]['itens']
        # homologar um; rejeitar outro (a nomeação recusada desaparece)
        assert self.dir.post(API + 'delegado/', {'id': d[0]['id'], 'decisao': 'HOMOLOGAR'}, format='json').status_code == 200
        assert self.dir.post(API + 'delegado/', {'id': d[1]['id'], 'decisao': 'REJEITAR'}, format='json').status_code == 200
        from apps.pedagogico.models import DelegadoDisciplina
        estados = sorted(DelegadoDisciplina.objects.values_list('estado', flat=True))
        assert estados == ['HOMOLOGADO'] and self._tipos()[0] == 0
        # nomear de novo (outro professor) volta a ficar pendente
        assert self.dap.post('/api/v1/pedagogico/coordenadores/delegado/', {'disciplina_nome': 'Matemática', 'professor_id': str(outro.id), 'ano_letivo': '2026'}, format='json').status_code == 201
        assert self._tipos()[0] == 1
        # a lista dos coordenadores mostra o estado
        lista = self.dap.get('/api/v1/pedagogico/coordenadores/?ano=2026').data['data']['delegados']
        assert {x['disciplina']: x['estado'] for x in lista} == {'Física': 'HOMOLOGADO', 'Matemática': 'PENDENTE_HOMOLOGACAO'}

    def test_financas_aparecem_e_decidem_pelo_endpoint_proprio(self):
        from apps.pagamentos.models import FolhaSalario, ItemPatrimonio, TransacaoFinanceira
        TransacaoFinanceira.objects.create(escola=self.escola, tipo='DESPESA', categoria='Material', descricao='Giz', valor=500,
                                           data=datetime.date(2026, 11, 2))
        FolhaSalario.objects.create(escola=self.escola, funcionario_nome='Maria', funcionario_cargo='Professora', mes=11, ano=2026,
                                    salario_base=10000, salario_liquido=9000)
        ItemPatrimonio.objects.create(escola=self.escola, codigo='MOB-1', nome='Carteira', sala_localizacao='Sala 1', quantidade=10)
        d = self.dir.get(API + '?so_total=1').data['data']
        assert d['total'] == 3 and d['por_sector']['FINANCAS'] == 3
        itens = [i for s in self.dir.get(API).data['data']['sectores'] for i in s['itens']]
        assert {i['tipo'] for i in itens} == {'TRANSACAO', 'FOLHA', 'PATRIMONIO'}
        for i in itens:
            r = self.dir.post(i['homologar']['url'], i['homologar']['corpo'], format='json')
            assert r.status_code in (200, 201), (i['tipo'], r.status_code, getattr(r, 'data', None))
        assert self.dir.get(API + '?so_total=1').data['data']['total'] == 0
    def test_isolamento_entre_escolas(self):
        self.dap.post('/api/v1/pedagogico/coordenadores/director-turma/', {'turma_id': str(self.t1.id), 'professor_id': str(self.prof.id)}, format='json')
        outro = _cliente('dir2@sige.mz', 'Dir12345!')
        assert outro.get(API).data['data']['total'] == 0
        assert outro.post(API + 'director-turma/', {'turma_id': str(self.t1.id), 'decisao': 'HOMOLOGAR'}, format='json').status_code == 400
        self.t1.refresh_from_db()
        assert self.t1.dt_status_homologacao == 'PENDENTE_HOMOLOGACAO'
