import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.disciplinas import ciclo2
from apps.disciplinas.models import AreaSeccao, Disciplina
from apps.pautas.services import categorizar_area, obter_disciplinas_pauta_turma
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from apps.turmas.views import executar_distribuicao_alunos
from common.utils.avaliacoes_mocambique import obter_disciplinas_plano_curricular

A1 = 'Área de Comunicação e Ciências Sociais - A1'
B4 = 'Área de Matemática e Ciências Naturais - B4'
TRONCO = ['Língua Portuguesa', 'Língua Inglesa', 'Matemática', 'Introdução à Filosofia',
          'Tecnologias de Informação e Comunicação', 'Educação Física']


@pytest.mark.django_db
class TestPlano2Ciclo:
    def setup_method(self):
        cache.clear()
        plano = Plano.objects.create(nome='PLANO_2C_TEST', preco=2000, duracao_dias=30)
        self.escola = Escola.objects.create(
            nome='Escola 2C', nif_cnpj='NIF_2C', email='2c@sige.mz', status='ATIVA', plano=plano,
            config_classes_exames={'9ª Classe': True, '11ª Classe': False},
        )
        Usuario.objects.create_user(email='admin.2c@sige.mz', password='PassA123!', role='ADMIN_ESCOLA', escola=self.escola)
        self.client = APIClient()
        res = self.client.post('/api/v1/auth/login/', {'email': 'admin.2c@sige.mz', 'password': 'PassA123!'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")

    def _guardar(self, categoria, disciplinas, **extra):
        corpo = {'classe': '11ª Classe', 'categoria': categoria, 'disciplinas': disciplinas, 'carga_horaria': 4, **extra}
        return self.client.post('/api/v1/plano-curricular/2ciclo/', corpo, format='json')

    def test_guarda_a_categoria_reaproveita_disciplinas_e_tronco_fica_geral(self):
        ja = Disciplina.objects.create(escola=self.escola, classe='11ª Classe', codigo='MAT-11', nome='Matemática',
                                       carga_horaria=5)
        r = self._guardar('A1', TRONCO + ['História', 'Geografia', 'Língua Francesa'])
        assert r.status_code == 200, r.data
        assert r.data['data']['nome'] == A1 and r.data['novas'] == 8
        r = self._guardar('B4', TRONCO + ['Desenho e Geometria Descritiva', 'Física', 'Química'])
        assert r.status_code == 200, r.data
        assert r.data['novas'] == 3
        assert Disciplina.objects.filter(escola=self.escola, nome='Matemática').count() == 1
        ja.refresh_from_db()
        assert ja.area == 'Geral' and ja.carga_horaria == 5
        assert AreaSeccao.objects.filter(escola=self.escola).count() == 2

        dados = self.client.get('/api/v1/plano-curricular/2ciclo/?classe=11ª Classe').data['data']
        a1 = dados['seccoes'][0]['categorias'][0]
        assert a1['nome_area'] == A1 and len(a1['gravadas']) == 9 and not a1['extras']

        lista = self.client.get('/api/v1/alunos/disciplinas-inscricao', {'classe': '11ª Classe', 'area': A1}).data
        assert lista['categoria'] == 'A1'
        grupos = {d['nome']: d['grupo'] for d in lista['data']}
        assert len(grupos) == 9 and grupos['História'] == 'categoria' and grupos['Matemática'] == 'tronco'
        assert 'Química' not in grupos

    def test_pautas_e_documentos_usam_as_disciplinas_da_categoria(self):
        self._guardar('A1', TRONCO + ['História', 'Geografia', 'Língua Francesa'])
        self._guardar('B4', TRONCO + ['Desenho e Geometria Descritiva', 'Física', 'Química'])
        turma = Turma.objects.create(escola=self.escola, nome='Turma 1', grau_ano='11ª Classe', area=A1)
        nomes = {d.nome for d in obter_disciplinas_pauta_turma(turma)}
        assert 'História' in nomes and 'Química' not in nomes and len(nomes) == 9

        class Ficha:
            classe, area, turma, escola = '11ª Classe', A1, None, self.escola

        docs = {d['nome'] for d in obter_disciplinas_plano_curricular(Ficha(), self.escola)}
        # A pauta usa os nomes curtos oficiais («TIC», «Filosofia»): compara-se por matéria
        assert len(docs) == 9 and {ciclo2.chave(n) for n in docs} == {ciclo2.chave(n) for n in nomes}

    def test_cada_disciplina_tem_a_sua_carga_horaria(self):
        nomes = ['Matemática', 'História']
        r = self._guardar('A1', nomes, carga_horaria='', cargas={'Matemática': 5, 'História': '3'})
        assert r.status_code == 200, r.data
        horas = lambda: dict(Disciplina.objects.filter(escola=self.escola).values_list('nome', 'carga_horaria'))
        assert horas() == {'Matemática': 5, 'História': 3}
        # Alterar actualiza a disciplina; sem valor para uma existente mantém o que estava
        assert self._guardar('A1', nomes, carga_horaria='', cargas={'História': 4}).status_code == 200
        assert horas() == {'Matemática': 5, 'História': 4}
        cargas = self.client.get('/api/v1/plano-curricular/2ciclo/?classe=11ª Classe').data['data']['cargas']
        assert cargas == {'Matemática': 5, 'História': 4}
        r = self._guardar('A1', nomes, carga_horaria='', cargas={'Matemática': 120})
        assert r.status_code == 400 and 'Matemática' in r.data['message']
        r = self._guardar('A1', nomes + ['Geografia'], carga_horaria='', cargas={})
        assert r.status_code == 400 and 'Geografia' in r.data['message']
        assert horas() == {'Matemática': 5, 'História': 4}

    def _alunos(self, area, quantos, prefixo):
        for i in range(quantos):
            Aluno.objects.create(escola=self.escola, matricula=f'{prefixo}{i}', nome=f'Aluno {prefixo}{i}',
                                 classe='11ª Classe', area=area, data_nascimento='2009-01-01', genero='M')

    def _formar(self):
        return self.client.post('/api/v1/escola-admin/turmas/gerar-e-enturmar-automatico',
                                {'grau_ano': '11ª Classe', 'capacidade_maxima': 2, 'ano_letivo': '2026'}, format='json')

    def _turmas(self):
        ordem = sorted(Turma.objects.filter(escola=self.escola), key=lambda t: int(t.nome.split()[-1]))
        return [(t.nome, t.area, t.alunos.count()) for t in ordem]

    def test_formacao_de_turmas_segue_a_ordem_das_areas_e_enche_cada_turma(self):
        self._guardar('A1', TRONCO + ['História'])
        self._guardar('B4', TRONCO + ['Física'])
        self._alunos(B4, 3, 'b')  # inscritos primeiro: mesmo assim a Área A fica com as primeiras turmas
        self._alunos(A1, 3, 'a')
        self._alunos('', 1, 'x')  # sem área: não se enturma

        previa = self.client.get('/api/v1/escola-admin/turmas/previa-formacao-automatica',
                                 {'ano_letivo': '2026', 'capacidade_maxima': 2}).data
        assert [g['area'] for g in previa['grupos']] == [A1, B4] and previa['sem_area'] == 1

        r = self._formar()
        assert r.status_code == 200, r.data
        assert self._turmas() == [('Turma 1', A1, 2), ('Turma 2', A1, 1), ('Turma 3', B4, 2), ('Turma 4', B4, 1)]

        # A turma incompleta da própria área completa-se antes de abrir outra
        self._alunos(A1, 2, 'n')
        assert self._formar().status_code == 200
        assert self._turmas() == [('Turma 1', A1, 2), ('Turma 2', A1, 2), ('Turma 3', B4, 2), ('Turma 4', B4, 1),
                                  ('Turma 5', A1, 1)]
        assert Aluno.objects.get(escola=self.escola, nome='Aluno x0').turma is None

        r = self.client.post('/api/v1/escola-admin/turmas/renumerar-turmas', {'ano_letivo': '2026'}, format='json')
        assert r.status_code == 200, r.data
        assert [a for _, a, _ in self._turmas()] == [A1, A1, A1, B4, B4]

    def test_turma_seguinte_da_area_so_com_a_anterior_completa(self):
        self._guardar('A1', TRONCO + ['História'])
        self._guardar('B4', TRONCO + ['Física'])
        url = '/api/v1/escola-admin/turmas'
        lote = lambda **extra: self.client.post(f'{url}/criar-lote', {
            'grau_ano': '11ª Classe', 'area': A1, 'capacidade_maxima': 2, 'quantidade': 1, **extra}, format='json')
        uma = lambda nome, area: self.client.post(url, {
            'nome': nome, 'grau_ano': '11ª Classe', 'area': area, 'capacidade_maxima': 2}, format='json')

        assert lote(quantidade=2).status_code == 400 and not Turma.objects.filter(escola=self.escola).exists()
        assert lote().status_code == 201
        assert lote().status_code == 400
        assert uma('Turma 2', A1).status_code == 400
        assert uma('Turma 2', B4).status_code == 201          # a regra é por área

        self._alunos(A1, 2, 'c')
        assert self._formar().status_code == 200                # completa a Turma 1
        self._alunos(A1, 3, 'd')
        assert lote(quantidade=3, distribuir_automaticamente=True).status_code == 400
        r = lote(quantidade=2, distribuir_automaticamente=True)
        assert r.status_code == 201, r.data
        assert [n for _, a, n in self._turmas() if a == A1] == [2, 2, 1]

    def test_distribuicao_nunca_poe_o_aluno_noutra_area(self):
        self._guardar('A1', TRONCO + ['História'])
        turma = Turma.objects.create(escola=self.escola, nome='Turma 1', grau_ano='11ª Classe', area=A1, ano_letivo='2026')
        self._alunos(B4, 1, 'b')
        alocados, _ = executar_distribuicao_alunos(self.escola, [turma], grau_ano='11ª Classe')
        assert alocados == 0 and not turma.alunos.exists()

    def test_area_de_comunicacao_e_do_ramo_de_letras(self):
        assert categorizar_area(A1)[0] == 'LETRAS'
        assert categorizar_area(B4) == ('CIENCIAS', 'CIENCIAS_DESENHO')
        assert categorizar_area('Ciências com Biologia') == ('CIENCIAS', 'CIENCIAS_BIOLOGIA')

    def test_recusa_fora_do_2_ciclo_disciplina_alheia_e_sem_carga(self):
        r = self._guardar('A1', TRONCO, classe='9ª Classe')
        assert r.status_code == 400
        assert self._guardar('A1', ['Química']).status_code == 400
        assert self._guardar('A1', TRONCO, carga_horaria='').status_code == 400
        assert not Disciplina.objects.filter(escola=self.escola).exists()
