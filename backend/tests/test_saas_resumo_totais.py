"""Resumo SaaS do Super Admin: total pago, pendente (por vencer) e em atraso (vencido)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, SaasAssinatura, SaasFatura, SaasPagamento, SaasPlano
from apps.tenants.saas_middleware import limpar_cache_assinatura


@pytest.mark.django_db
class TestSaasResumoTotais:
    def setup_method(self):
        limpar_cache_assinatura()
        self.client = APIClient()
        self.plano = SaasPlano.objects.create(nome='Plano Totais', preco_mensal=Decimal('1500'))
        self.super = Usuario.objects.create_superuser(email='tot.super@sige.mz', password='AdminPassword2026!', nome='Super')
        self.escola = Escola.objects.create(nome='Escola SaaS Totais', nif_cnpj='NUIT_SAAS_TOT', email='saastot@sige.mz', status='ATIVA')
        self.hoje = timezone.localdate()
        self.ass = SaasAssinatura.objects.create(
            instituicao=self.escola, plano=self.plano, periodicidade='mensal', modo_data_limite='manual',
            dias_tolerancia=5, dias_ate_suspensao=15, estado='fatura_pendente',
            proxima_fatura_em=self.hoje + timedelta(days=30))

    def _fatura(self, numero, limite, valor, estado='aberta', pago='0'):
        return SaasFatura.objects.create(
            assinatura=self.ass, instituicao=self.escola, numero_fatura=numero,
            periodo_inicio=self.hoje - timedelta(days=90 + len(numero)), periodo_fim=self.hoje - timedelta(days=60),
            valor=Decimal(valor), valor_pago=Decimal(pago), data_abertura=self.hoje - timedelta(days=40),
            data_limite=limite, data_limite_manual=limite, estado=estado)

    def test_resumo_devolve_pago_pendente_e_atraso(self):
        self._fatura('FAT-T-1', self.hoje - timedelta(days=10), '1500')                      # vencida: atraso
        self._fatura('FAT-T-22', self.hoje - timedelta(days=2), '1000', estado='em_atraso')  # em atraso
        self._fatura('FAT-T-333', self.hoje + timedelta(days=15), '2000')                    # por vencer: pendente
        paga = self._fatura('FAT-T-4444', self.hoje - timedelta(days=20), '3000', estado='paga', pago='3000')
        SaasPagamento.objects.create(fatura=paga, instituicao=self.escola, metodo='M-Pesa', referencia='REFT1',
                                     valor=Decimal('3000'), estado='confirmado', confirmado_em=timezone.now())

        self.client.force_authenticate(user=self.super)
        res = self.client.get('/api/v1/saas/resumo')
        assert res.status_code == 200
        d = res.json()['data']
        assert d['total_pago_mzn'] == 3000.0
        assert d['valor_em_atraso_mzn'] == 2500.0
        assert d['faturas_em_atraso'] == 2
        assert d['valor_pendente_mzn'] == 2000.0
        assert d['valor_em_divida_mzn'] == 4500.0  # pendente + atraso
