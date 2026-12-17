"""Decisões do Director guardadas SEPARADAS por sector e resposta (notificação) a cada sector que submeteu."""
import datetime

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.documentos.models import CalendarioEscolar
from apps.pedagogico.models import DecisaoHomologacao
from apps.professores.models import Professor
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

API = '/api/v1/pedagogico/homologacao/'
DEC = API + 'decididos/'


def _cliente(email, senha):
    c = APIClient()
    res = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
    return c


@pytest.mark.django_db
class TestHomologacaoDecididos:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_DEC', preco=2000, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola D', nif_cnpj='NIF_DEC_A', email='a@sige.mz', status='ATIVA', plano=plano)
        self.outra = Escola.objects.create(nome='Escola E', nif_cnpj='NIF_DEC_B', email='b@sige.mz', status='ATIVA', plano=plano)
        for email, role, esc in (('dap@sige.mz', 'DAP', self.escola), ('dir@sige.mz', 'DIRECTOR_ESCOLA', self.escola),
                                 ('fin@sige.mz', 'FINANCEIRO', self.escola), ('sec@sige.mz', 'CHEFE_SECRETARIA', self.escola),
                                 ('prof@sige.mz', 'PROFESSOR', self.escola), ('dir2@sige.mz', 'DIRECTOR_ESCOLA', self.outra)):
            Usuario.objects.create_user(email=email, password='Senha12345!', role=role, escola=esc)
        self.prof = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Um', email='p1@sige.mz', especialidade='Mat')
        self.t1 = Turma.objects.create(escola=self.escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
        self.dap, self.dir, self.fin, self.sec, self.prof_c = (_cliente(e, 'Senha12345!') for e in
                                                               ('dap@sige.mz', 'dir@sige.mz', 'fin@sige.mz', 'sec@sige.mz', 'prof@sige.mz'))

    def _nomear_e_decidir(self, decisao, motivo=''):
        self.dap.post('/api/v1/pedagogico/coordenadores/director-turma/', {'turma_id': str(self.t1.id), 'professor_id': str(self.prof.id)}, format='json')
        return self.dir.post(API + 'director-turma/', {'turma_id': str(self.t1.id), 'decisao': decisao, 'motivo': motivo}, format='json')

    def _financas(self):
        from apps.pagamentos.models import TransacaoFinanceira
        x = TransacaoFinanceira.objects.create(escola=self.escola, tipo='DESPESA', categoria='Material', descricao='Giz', valor=500,
                                               data=datetime.date(2026, 11, 2))
        return self.dir.post(f'/api/v1/pagamentos/transacoes/{x.id}/aprovar/', {}, format='json')

    def test_homologacao_e_rejeicao_ficam_registadas_por_sector(self):
        assert self._nomear_e_decidir('HOMOLOGAR').status_code == 200
        user = Usuario.objects.get(email='dap@sige.mz')
        ev = CalendarioEscolar.objects.create(escola=self.escola, titulo='Teste de Matemática', tipo='AVALIACAO_TESTE',
                                              data_inicio=datetime.date(2026, 11, 20), status_aprovacao='PROPOSTO_DAP', criado_por=user)
        assert self.dir.post(API + 'calendario/', {'id': str(ev.id), 'decisao': 'REJEITAR', 'motivo': 'Data coincide com o exame'}, format='json').status_code == 200
        assert self._financas().status_code in (200, 201)
        d = self.dir.get(DEC).data['data']
        por = {s['id']: s for s in d['sectores']}
        # separado: cada sector com os seus números, nada aglomerado
        assert (por['PEDAGOGICO']['homologados'], por['PEDAGOGICO']['rejeitados']) == (1, 1)
        assert (por['SECRETARIA']['total'], por['FINANCAS']['homologados']) == (0, 1)
        assert d['total_filtrado'] == 3
        # filtros em cascata: sector -> tipo -> decisão
        r = self.dir.get(DEC + '?sector=PEDAGOGICO&decisao=REJEITADO').data['data']
        assert [i['tipo'] for i in r['itens']] == ['CALENDARIO'] and r['itens'][0]['motivo'] == 'Data coincide com o exame'
        assert {i['sector'] for i in self.dir.get(DEC + '?sector=FINANCAS').data['data']['itens']} == {'FINANCAS'}
        assert [i['tipo'] for i in self.dir.get(DEC + '?tipo=DIRECTOR_TURMA').data['data']['itens']] == ['DIRECTOR_TURMA']
        # o evento recusado já foi retirado do calendário, mas a decisão fica registada com o título
        assert not CalendarioEscolar.objects.filter(id=ev.id).exists()
        assert DecisaoHomologacao.objects.get(tipo='CALENDARIO').titulo == 'Calendário — Teste de Matemática'

    def test_cada_sector_so_ve_a_sua_resposta_e_e_notificado(self):
        self._nomear_e_decidir('REJEITAR', 'Professor sem horário disponível')
        self._financas()
        # Pedagógico: 1 resposta nova (rejeitada, com o motivo); não vê as Finanças
        n = self.dap.get(DEC + '?so_total=1').data['data']
        assert n['novas'] == 1 and n['rejeitadas_novas'] == 1 and n['homologadas_novas'] == 0
        assert n['ultima']['titulo'].startswith('Director de Turma') and n['ultima']['motivo'] == 'Professor sem horário disponível'
        lista = self.dap.get(DEC).data['data']
        assert [s['id'] for s in lista['sectores']] == ['PEDAGOGICO'] and lista['itens'][0]['nova'] is True
        # Finanças: só vê a sua; Secretaria não tem nada e não vê as dos outros
        assert self.fin.get(DEC + '?so_total=1').data['data']['homologadas_novas'] == 1
        assert [i['sector'] for i in self.fin.get(DEC).data['data']['itens']] == ['FINANCAS']
        assert self.sec.get(DEC + '?so_total=1').data['data']['novas'] == 0 and self.sec.get(DEC).data['data']['itens'] == []
        # um sector não consegue espreitar outro pelo filtro
        assert {i['sector'] for i in self.fin.get(DEC + '?sector=PEDAGOGICO').data['data']['itens']} == {'FINANCAS'}
        # ao abrir a página o aviso desaparece
        assert self.dap.post(DEC + 'vistas/', {}, format='json').status_code == 200
        assert self.dap.get(DEC + '?so_total=1').data['data']['novas'] == 0
        assert self.dap.get(DEC).data['data']['itens'][0]['nova'] is False
        # nova decisão volta a avisar só esse sector
        self._financas()
        assert self.dap.get(DEC + '?so_total=1').data['data']['novas'] == 0
        assert self.fin.get(DEC + '?so_total=1').data['data']['novas'] == 2

    def test_transferencia_rejeitada_responde_a_secretaria_com_motivo(self):
        from apps.alunos.models import Aluno, TransferenciaAnulacao
        aluno = Aluno.objects.create(escola=self.escola, nome='Aluno', apelido='Teste', matricula='A-1', status='ATIVO',
                                    data_nascimento='2012-01-01', genero='M', turma=self.t1)
        sec_user = Usuario.objects.get(email='sec@sige.mz')
        tr = TransferenciaAnulacao.objects.create(escola=self.escola, aluno=aluno, tipo='ANULACAO_MATRICULA', motivo='Desistência',
                                                  solicitado_por=sec_user)
        r = self.dir.post(f'/api/v1/alunos/transferencias/{tr.id}/rejeitar/', {'motivo': 'Documentos em falta'}, format='json')
        assert r.status_code == 200, r.data
        i = self.sec.get(DEC).data['data']['itens'][0]
        assert (i['sector'], i['tipo'], i['decisao'], i['motivo'], i['proposto_por']) == ('SECRETARIA', 'TRANSFERENCIA', 'REJEITADO', 'Documentos em falta', sec_user.nome)

    def test_aprovacao_financeira_repetida_nao_duplica(self):
        from apps.pagamentos.models import TransacaoFinanceira
        x = TransacaoFinanceira.objects.create(escola=self.escola, tipo='RECEITA', categoria='Doação', descricao='Doação', valor=900,
                                               data=datetime.date(2026, 11, 3))
        for _ in range(2):
            self.dir.post(f'/api/v1/pagamentos/transacoes/{x.id}/aprovar/', {}, format='json')
        assert DecisaoHomologacao.objects.filter(tipo='TRANSACAO').count() == 1

    def test_permissoes_e_isolamento_entre_escolas(self):
        self._nomear_e_decidir('HOMOLOGAR')
        assert self.prof_c.get(DEC).status_code == 403          # professor não tem respostas
        outro = _cliente('dir2@sige.mz', 'Senha12345!')
        d = outro.get(DEC).data['data']
        assert d['total_filtrado'] == 0 and all(s['total'] == 0 for s in d['sectores'])
