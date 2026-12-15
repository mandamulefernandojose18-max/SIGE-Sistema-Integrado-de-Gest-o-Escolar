import pytest
from rest_framework.test import APIClient
from apps.accounts.models import Usuario
from apps.professores.models import Professor
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma


def _cliente(email, senha):
    c = APIClient()
    res = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
    return c


@pytest.mark.django_db
class TestMeusCargos:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_MC', preco=2000, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola A', nif_cnpj='NIF_MC_A', email='mca@sige.mz', status='ATIVA', plano=plano)
        self.prof = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Um', email='mc1@sige.mz', especialidade='Matematica')
        self.sem_cargo = Professor.objects.create(escola=self.escola, nome='Prof', apelido='Dois', email='mc2@sige.mz', especialidade='Fisica')
        for p, senha in ((self.prof, 'Prof12345!'), (self.sem_cargo, 'Prof12345!')):
            u = Usuario.objects.get(professor_id=p.id)
            u.set_password(senha)
            u.save()

    def test_sem_cargo_nao_ve_paginas_de_cargo(self):
        res = _cliente('mc2@sige.mz', 'Prof12345!').get('/api/v1/atribuicoes/meus-cargos/')
        assert res.status_code == 200
        assert not any(res.data['data'].values())

    def test_director_de_turma_so_ele(self):
        Turma.objects.create(escola=self.escola, nome='10A', grau_ano='10 Classe', ano_letivo='2026', director_turma=self.prof)
        d = _cliente('mc1@sige.mz', 'Prof12345!').get('/api/v1/atribuicoes/meus-cargos/').data['data']
        assert d['director_turma'] is True and d['director_classe'] is False
        outro = _cliente('mc2@sige.mz', 'Prof12345!').get('/api/v1/atribuicoes/meus-cargos/').data['data']
        assert outro['director_turma'] is False
