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

    def test_valor_zero_recusado(self):
        res = self.gerar(valor=0)
        assert res.status_code == 400
        assert not Pagamento.objects.filter(escola=self.escola).exists()

    def test_referencia_invalida_recusada(self):
        for ref in ('Janeiro', '2026-13', 'MATRIC-26', 'EXAME-2026-3E', ''):
            assert self.gerar(mes_referencia=ref).status_code == 400, ref
        assert not Pagamento.objects.filter(escola=self.escola).exists()

    def test_resposta_traz_resumo_para_mostrar_o_resultado(self):
        res = self.gerar(mes_referencia='2026-03', descricao='Mensalidade de 2026-03')
        assert res.status_code == 200, res.data
        assert res.data['tipo'] == 'MENSALIDADE'
        assert res.data['referencia'] == '2026-03'
        assert res.data['totalGerados'] == 2
        assert res.data['valorTotal'] == 1000.0
        assert res.data['anoLetivo'] == '2026'

    def test_alunos_activos_sem_turma_sao_avisados(self):
        Aluno.objects.create(escola=self.escola, turma=None, matricula='SEM', nome='Sem Turma',
                             data_nascimento='2009-01-01', genero='M')
        res = self.gerar()
        assert res.status_code == 200
        assert res.data['semTurma'] == 1
        assert 'sem turma' in res.data['message']
        assert not Pagamento.objects.filter(aluno__matricula='SEM').exists()

    def test_listagem_devolve_classe_turma_e_tipo(self):
        self.gerar(classe='12ª Classe', mes_referencia='EXAME-2026-1E')
        lista = self.client.get('/api/v1/pagamentos/?ano_letivo=2026').data['data']
        assert len(lista) == 1
        assert lista[0]['tipo'] == 'EXAME'
        assert lista[0]['classe'] == '12ª Classe'
        assert lista[0]['turma_id'] == str(self.t12.id)

    def test_geracao_fica_na_auditoria(self):
        from apps.accounts.models import LogAuditoria
        self.gerar()
        log = LogAuditoria.objects.filter(entidade='PAGAMENTO', acao='GERACAO_LOTE', escola=self.escola).first()
        assert log is not None and 'MATRIC-2026' in log.descricao

    def test_excel_do_relatorio_por_tipo_cumpre_as_regras_de_excel(self):
        """O botão «Exportar Excel» de «Ver as cobranças geradas» usa a exportação de tabelas (guardar_xlsx_seguro)."""
        import io
        from openpyxl import load_workbook
        cab = ['Tipo / Referência', 'Cobranças', 'Alunos', 'Facturado (MZN)', 'Pago (MZN)', 'Pendente (MZN)', 'Em atraso (MZN)', 'Taxa de cobrança']
        linhas = [
            ['MATRÍCULAS', '2', '2', '1.000,00', '500,00', '500,00', '0,00', '50%'],
            ['Referência MATRIC-2026', '2', '2', '1.000,00', '500,00', '500,00', '0,00', '50%'],
            ['MENSALIDADES', '1', '1', '1.000,00', '0,00', '0,00', '1.000,00', '0%'],
            ['=SOMA(A1:A9)', '0', '0', '0,00', '0,00', '0,00', '0,00', '0%'],
            ['TOTAL GERAL', '3', '3', '2.000,00', '500,00', '500,00', '1.000,00', '25%'],
        ]
        res = self.client.post('/api/v1/impressao/exportar-tabela/xlsx/', {
            'titulo': 'Relatório de Cobranças por Tipo', 'subtitulo': 'Ano Lectivo 2026 — Todos os tipos',
            'cabecalhos': cab, 'linhas': linhas, 'orientacao': 'landscape',
            'nomeFicheiro': 'Cobrancas_Relatorio_por_Tipo_2026.xlsx'}, format='json')
        assert res.status_code == 200
        wb = load_workbook(io.BytesIO(res.content))
        ws = wb.active
        celulas = [c for row in ws.iter_rows() for c in row if c.value not in (None, '')]
        textos = [str(c.value) for c in celulas]
        for h in cab:
            assert h in textos, h
        assert 'TOTAL GERAL' in textos
        assert all(c.data_type != 'f' for c in celulas), 'sem fórmulas (um valor iniciado por = fica texto)'
        assert all(c.font.name == 'Times New Roman' and c.font.sz == 12 for c in celulas), 'Times New Roman 12'

    def test_secretaria_nao_gera_cobrancas(self):
        Usuario.objects.create_user(email='sec.a@sige.edu.mz', password='PassA123!',
                                    role='SECRETARIA', escola=self.escola)
        c = APIClient()
        r = c.post('/api/v1/auth/login/', {'email': 'sec.a@sige.edu.mz', 'password': 'PassA123!'}, format='json')
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")
        res = c.post('/api/v1/pagamentos/gerar-turma/', {'mes_referencia': 'MATRIC-2026', 'valor': 500,
                     'data_vencimento': '2026-12-20', 'descricao': 'Taxa'}, format='json')
        assert res.status_code == 403
        assert not Pagamento.objects.filter(escola=self.escola).exists()
