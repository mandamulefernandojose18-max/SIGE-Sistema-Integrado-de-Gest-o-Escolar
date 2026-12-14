import pytest
from rest_framework.test import APIClient
from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from apps.alunos.models import Aluno


@pytest.mark.django_db
class TestCertificadoSoClassesComExame:
    def setup_method(self):
        self.client = APIClient()
        plano = Plano.objects.create(nome='PLANO_CERT_EXAME', preco=1500, duracao_dias=30)
        self.escola = Escola.objects.create(
            nome='Escola Cert Exame', nif_cnpj='55443322', email='certexame@sige.mz',
            status='ATIVA', plano=plano, ano_letivo_ativo='2026',
            config_classes_exames={'8ª Classe': False, '10ª Classe': True},
        )
        Usuario.objects.create_user(
            email='admin.certexame@sige.mz', password='TestPassword123!',
            role='ADMIN_ESCOLA', escola=self.escola,
        )
        self.turma_sem = Turma.objects.create(escola=self.escola, nome='8ª A', grau_ano='8ª Classe', ano_letivo='2026')
        self.turma_com = Turma.objects.create(escola=self.escola, nome='10ª A', grau_ano='10ª Classe', ano_letivo='2026')
        self.aluno_sem = Aluno.objects.create(
            escola=self.escola, turma=self.turma_sem, matricula='2026801',
            nome='Ana', apelido='Mucavele', data_nascimento='2012-05-20', genero='F',
        )
        self.aluno_com = Aluno.objects.create(
            escola=self.escola, turma=self.turma_com, matricula='2026101',
            nome='Joao', apelido='Silva', data_nascimento='2009-05-20', genero='M',
        )
        res = self.client.post(
            '/api/v1/auth/login/',
            {'email': 'admin.certexame@sige.mz', 'password': 'TestPassword123!'},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")

    def test_certificado_individual_bloqueado_sem_exame(self):
        for sufixo in ('', '/pdf', '/docx', '/xlsx'):
            r = self.client.get(f'/api/v1/impressao/certificado/{self.aluno_sem.id}{sufixo}?carimbo=nao')
            assert r.status_code == 403, sufixo

    def test_certificado_individual_com_exame_sem_notas_fica_pendente(self):
        # Passa o filtro «classe com exame», mas sem avaliações o resultado é Pendente: sem certificado.
        r = self.client.get(f'/api/v1/impressao/certificado/{self.aluno_com.id}/pdf?carimbo=nao')
        assert r.status_code == 403
        assert 'pendentes' in str(r.data['detail'])

    def test_certificado_lote_bloqueado_sem_exame(self):
        r = self.client.get(f'/api/v1/impressao/lote/turma/{self.turma_sem.id}/pdf?tipo=CERTIFICADO')
        assert r.status_code == 403
        r = self.client.get(f'/api/v1/impressao/lote/turma/{self.turma_sem.id}?tipo=CERTIFICADO')
        assert r.status_code == 403

    def test_outros_documentos_mantem_se_sem_exame(self):
        assert self.client.get(f'/api/v1/impressao/boletim/{self.aluno_sem.id}/pdf?carimbo=nao').status_code == 200
        assert self.client.get(f'/api/v1/impressao/declaracao/{self.aluno_sem.id}/pdf?carimbo=nao').status_code == 200
        assert self.client.get(f'/api/v1/impressao/lote/turma/{self.turma_sem.id}?tipo=BOLETIM').status_code == 200

    def test_emissao_registo_certificado_bloqueada_sem_exame(self):
        r = self.client.post('/api/v1/certificados/', {'aluno': str(self.aluno_sem.id), 'tipo': 'CONCLUSAO'}, format='json')
        assert r.status_code in (400, 403)

    def test_lista_de_classes_marca_exame(self):
        r = self.client.get('/api/v1/impressao/classes')
        assert r.status_code == 200
        por_classe = {c['classe']: c['tem_exame'] for c in r.data['data']}
        assert por_classe == {'8ª Classe': False, '10ª Classe': True}



@pytest.mark.django_db
class TestCertificadoNaoParaReprovados:
    @pytest.fixture(autouse=True)
    def _plano_curricular_da_turma(self, monkeypatch):
        # O plano curricular real depende da área/secção; o teste fixa as duas disciplinas lançadas.
        monkeypatch.setattr(
            'apps.documentos.views.obter_disciplinas_plano_curricular',
            lambda aluno, escola: [{'nome': 'Matemática', 'codigo': 'MAT-10R'},
                                   {'nome': 'Português', 'codigo': 'POR-10R'}],
        )

    def setup_method(self):
        from apps.disciplinas.models import Disciplina
        from apps.notas.models import Nota
        self.client = APIClient()
        plano = Plano.objects.create(nome='PLANO_CERT_REPR', preco=1500, duracao_dias=30)
        self.escola = Escola.objects.create(
            nome='Escola Cert Repr', nif_cnpj='55443399', email='certrepr@sige.mz',
            status='ATIVA', plano=plano, ano_letivo_ativo='2026',
            config_classes_exames={'10ª Classe': True},
        )
        Usuario.objects.create_user(
            email='admin.certrepr@sige.mz', password='TestPassword123!',
            role='ADMIN_ESCOLA', escola=self.escola,
        )
        self.turma = Turma.objects.create(escola=self.escola, nome='10ª A', grau_ano='10ª Classe', ano_letivo='2026')
        d1 = Disciplina.objects.create(escola=self.escola, nome='Matemática', codigo='MAT-10R', ano_letivo='2026')
        self.aprovado = Aluno.objects.create(
            escola=self.escola, turma=self.turma, matricula='2026201',
            nome='Aprovado', apelido='Teste', data_nascimento='2009-05-20', genero='M')
        self.reprovado = Aluno.objects.create(
            escola=self.escola, turma=self.turma, matricula='2026202',
            nome='Reprovado', apelido='Teste', data_nascimento='2009-05-21', genero='F')
        for al, nota in ((self.aprovado, 14), (self.reprovado, 6)):
            for per in ('1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE'):
                Nota.objects.create(escola=self.escola, aluno=al, turma=self.turma, disciplina=d1,
                                    periodo=per, media_final=nota, resultado='x')
        # Pendente: tem nota só numa das duas disciplinas (a outra sem avaliação)
        d2 = Disciplina.objects.create(escola=self.escola, nome='Português', codigo='POR-10R', ano_letivo='2026')
        self.pendente = Aluno.objects.create(
            escola=self.escola, turma=self.turma, matricula='2026203',
            nome='Pendente', apelido='Teste', data_nascimento='2009-05-22', genero='M')
        for per in ('1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE'):
            Nota.objects.create(escola=self.escola, aluno=self.pendente, turma=self.turma, disciplina=d1,
                                periodo=per, media_final=14, resultado='x')
            for al in (self.aprovado, self.reprovado):
                Nota.objects.create(escola=self.escola, aluno=al, turma=self.turma, disciplina=d2,
                                    periodo=per, media_final=14 if al is self.aprovado else 6, resultado='x')
        res = self.client.post('/api/v1/auth/login/',
                               {'email': 'admin.certrepr@sige.mz', 'password': 'TestPassword123!'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")

    def test_pendente_sem_certificado_em_todos_os_caminhos(self):
        for sufixo in ('', '/pdf', '/docx', '/xlsx'):
            r = self.client.get(f'/api/v1/impressao/certificado/{self.pendente.id}{sufixo}?carimbo=nao')
            assert r.status_code == 403, sufixo
        r = self.client.get(f'/api/v1/impressao/lote/turma/{self.turma.id}?tipo=CERTIFICADO')
        ids = [str(d['aluno']['id']) for d in r.data['documentos']]
        assert str(self.aprovado.id) in ids and str(self.pendente.id) not in ids
        r = self.client.post('/api/v1/certificados/', {'aluno': str(self.pendente.id), 'tipo': 'CONCLUSAO'}, format='json')
        assert r.status_code in (400, 403)

    def test_individual_bloqueado_para_reprovado(self):
        for sufixo in ('', '/pdf', '/docx', '/xlsx'):
            r = self.client.get(f'/api/v1/impressao/certificado/{self.reprovado.id}{sufixo}?carimbo=nao')
            assert r.status_code == 403, sufixo

    def test_individual_permitido_para_aprovado(self):
        r = self.client.get(f'/api/v1/impressao/certificado/{self.aprovado.id}/pdf?carimbo=nao')
        assert r.status_code == 200

    def test_lote_exclui_reprovado(self):
        r = self.client.get(f'/api/v1/impressao/lote/turma/{self.turma.id}?tipo=CERTIFICADO')
        assert r.status_code == 200
        ids = [str(d['aluno']['id']) for d in r.data['documentos']]
        assert str(self.aprovado.id) in ids and str(self.reprovado.id) not in ids

    def test_emissao_registo_bloqueada_para_reprovado(self):
        r = self.client.post('/api/v1/certificados/', {'aluno': str(self.reprovado.id), 'tipo': 'CONCLUSAO'}, format='json')
        assert r.status_code in (400, 403)
        r = self.client.post('/api/v1/certificados/', {'aluno': str(self.aprovado.id), 'tipo': 'CONCLUSAO'}, format='json')
        assert r.status_code == 201