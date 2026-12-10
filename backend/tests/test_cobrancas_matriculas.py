"""Cobranças geradas a partir das Matrículas: por classe, por lista de classes (exame) ou escola inteira."""
import pytest
from rest_framework.test import APIClient
from apps.accounts.models import Usuario
from apps.tenants.models import Escola
from apps.turmas.models import Turma
from apps.alunos.models import Aluno
from apps.pagamentos.models import Pagamento


@pytest.mark.django_db
class TestCobrancasMatriculas:
    def setup_method(self):
        self.client = APIClient()
        self.escola = Escola.objects.create(nome='Escola A', nif_cnpj='NIF_A', email='a@sige.edu.mz',
                                            status='ATIVA', ano_letivo_ativo='2026')
        self.outra = Escola.objects.create(nome='Escola B', nif_cnpj='NIF_B', email='b@sige.edu.mz',
                                           status='ATIVA', ano_letivo_ativo='2026')
        Usuario.objects.create_user(email='admin.a@sige.edu.mz', password='PassA123!',
                                    role='ADMIN_ESCOLA', escola=self.escola)
        self.t10 = Turma.objects.create(escola=self.escola, nome='10A', grau_ano='10ª Classe', ano_letivo='2026')
        self.t12 = Turma.objects.create(escola=self.escola, nome='12A', grau_ano='12ª Classe', ano_letivo='2026')
        self.t_antiga = Turma.objects.create(escola=self.escola, nome='10A-2025', grau_ano='10ª Classe', ano_letivo='2025')
        tb = Turma.objects.create(escola=self.outra, nome='10B', grau_ano='10ª Classe', ano_letivo='2026')
        for i, t in enumerate([self.t10, self.t12, self.t_antiga]):
            Aluno.objects.create(escola=self.escola, turma=t, matricula=f'M{i}', nome=f'Aluno {i}',
                                 data_nascimento='2009-01-01', genero='M')
        Aluno.objects.create(escola=self.outra, turma=tb, matricula='MB', nome='Aluno B',
                             data_nascimento='2009-01-01', genero='F')
        res = self.client.post('/api/v1/auth/login/', {'email': 'admin.a@sige.edu.mz', 'password': 'PassA123!'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")

    def gerar(self, **extra):
        payload = {'mes_referencia': 'MATRIC-2026', 'valor': 500, 'data_vencimento': '2026-12-20',
                   'descricao': 'Taxa de Matrícula 2026', **extra}
        return self.client.post('/api/v1/pagamentos/gerar-turma/', payload, format='json')

    def test_escola_inteira_so_ano_activo_e_sem_duplicar(self):
        res = self.gerar()
        assert res.status_code == 200, res.data
        assert res.data['totalGerados'] == 2
        assert Pagamento.objects.filter(mes_referencia='MATRIC-2026', escola=self.escola).count() == 2
        assert not Pagamento.objects.filter(escola=self.outra).exists()
        # Segunda vez: já facturado
        res = self.gerar()
        assert res.status_code == 400
        assert res.data['totalExistentes'] == 2

    def test_por_classe_e_lista_de_classes_de_exame(self):
        res = self.gerar(classe='12ª Classe', mes_referencia='EXAME-2026-1E')
        assert res.status_code == 200 and res.data['totalGerados'] == 1
        res = self.gerar(classes=['10ª Classe'], mes_referencia='EXAME-2026-2E')
        assert res.status_code == 200 and res.data['totalGerados'] == 1
        assert Pagamento.objects.get(mes_referencia='EXAME-2026-2E').aluno.turma_id == self.t10.id

    def test_valor_negativo_recusado(self):
        assert self.gerar(valor=-1).status_code == 400
