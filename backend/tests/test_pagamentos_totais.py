"""Totais de propinas: pago/liquidado, pendente (por vencer) e em atraso (vencido), isolados por escola."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.pagamentos.models import Pagamento
from apps.pagamentos.resumo import historico_por_mes, resumo_propinas
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma


def _escola(nome, nif):
    plano = Plano.objects.get_or_create(nome='SAAS_TOTAIS', defaults={'preco': 5000, 'duracao_dias': 30})[0]
    return Escola.objects.create(nome=nome, nif_cnpj=nif, email=f'{nif.lower()}@sige.edu.mz', status='ATIVA', plano=plano)


def _aluno(escola, n):
    turma = Turma.objects.create(escola=escola, nome=f'10ª {n}', grau_ano='10ª')
    return Aluno.objects.create(escola=escola, turma=turma, matricula=f'MAT_TOT_{escola.nif_cnpj}_{n}',
                                nome=f'Aluno {n}', data_nascimento='2009-05-15', genero='M')


@pytest.mark.django_db
class TestTotaisPagamentos:
    def setup_method(self):
        self.client = APIClient()
        self.escola = _escola('Escola Totais A', 'NIF_TOT_A')
        self.outra = _escola('Escola Totais B', 'NIF_TOT_B')
        self.admin = Usuario.objects.create_user(email='admin.tot@sige.edu.mz', password='Password123!',
                                                 role='ADMIN_ESCOLA', escola=self.escola)
        self.a1 = _aluno(self.escola, 1)
        self.a2 = _aluno(self.escola, 2)
        self.b1 = _aluno(self.outra, 1)
        agora = timezone.now()

        def cobranca(escola, aluno, mes, valor, status, dias, pago=0):
            return Pagamento.objects.create(
                escola=escola, aluno=aluno, descricao=f'Propina {mes}', mes_referencia=mes,
                valor=valor, valor_pago=pago, status=status, data_vencimento=agora + timedelta(days=dias))

        cobranca(self.escola, self.a1, '2026-01', 1000, 'PAGO', -60, pago=1000)
        cobranca(self.escola, self.a1, '2026-02', 1000, 'PENDENTE', -30)   # vencida: atraso
        cobranca(self.escola, self.a1, '2026-03', 1000, 'PENDENTE', -5)    # vencida: atraso
        cobranca(self.escola, self.a2, '2026-02', 1000, 'PENDENTE', -10)   # vencida: atraso (2.º aluno)
        cobranca(self.escola, self.a2, '2026-12', 1500, 'PENDENTE', 20)    # por vencer: pendente
        cobranca(self.escola, self.a2, '2026-04', 800, 'PAGO', -3, pago=0)  # pago sem valor_pago gravado
        cobranca(self.escola, self.a2, '2026-05', 999, 'CANCELADO', -3)    # nunca conta
        cobranca(self.outra, self.b1, '2026-02', 7777, 'PENDENTE', -30)   # outra escola

    def test_resumo_separa_pago_pendente_e_atraso(self):
        r = resumo_propinas(Pagamento.objects.filter(escola=self.escola))
        assert r['total_pago'] == Decimal('1800.00')       # 1000 + 800 (valor, pois valor_pago estava a 0)
        assert r['total_em_atraso'] == Decimal('3000.00')  # 3 cobranças vencidas
        assert r['total_pendente'] == Decimal('1500.00')   # só a que ainda não venceu
        assert r['total_em_aberto'] == Decimal('4500.00')
        assert r['qtd_em_atraso'] == 3
        assert r['alunos_em_atraso'] == 2
        assert r['qtd_pagas'] == 2
        assert r['taxa_cobranca'] == round(1800 / 6300 * 100, 1)

    def test_atraso_gravado_como_atrasado_tambem_conta(self):
        Pagamento.objects.filter(escola=self.escola, mes_referencia='2026-12').update(status='ATRASADO')
        r = resumo_propinas(Pagamento.objects.filter(escola=self.escola))
        assert r['total_em_atraso'] == Decimal('4500.00')
        assert r['total_pendente'] == Decimal('0.00')

    def test_sem_cobrancas_devolve_zeros(self):
        r = resumo_propinas(Pagamento.objects.none())
        assert r['total_pago'] == 0 and r['total_em_atraso'] == 0 and r['total_pendente'] == 0
        assert r['taxa_cobranca'] == 0.0

    def test_historico_e_real_e_ordenado(self):
        meses = historico_por_mes(Pagamento.objects.filter(escola=self.escola))
        assert [m['mes'] for m in meses] == ['2026-01', '2026-02', '2026-03', '2026-04', '2026-12']
        fev = next(m for m in meses if m['mes'] == '2026-02')
        assert fev['atrasado'] == 2000.0 and fev['recebido'] == 0.0

    def test_endpoint_stats_so_da_propria_escola(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get('/api/v1/pagamentos/stats')
        assert res.status_code == 200
        d = res.data['data']
        assert d['totalPago'] == 1800.0
        assert d['totalEmAtraso'] == 3000.0 and d['totalAtrasado'] == 3000.0
        assert d['totalPendente'] == 1500.0
        assert d['qtdEmAtraso'] == 3 and d['alunosEmAtraso'] == 2
        assert d['totalFaturado'] == 6300.0  # nada da escola B (7777) nem do cancelado (999)

    def test_endpoint_stats_respeita_o_ano_lectivo(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get('/api/v1/pagamentos/stats?ano_letivo=1999')
        assert res.status_code == 200
        assert res.data['data']['totalFaturado'] == 0.0
