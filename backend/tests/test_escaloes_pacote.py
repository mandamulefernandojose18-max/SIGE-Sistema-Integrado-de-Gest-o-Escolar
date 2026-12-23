"""Planos com escalões de volume: validação, mensalidade (maior entre tarifa x activos e mínimo), facturação e simulador."""
import pytest
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants import pacotes as P
from apps.tenants.models import Escola, Pacote, SaasPlano, SaasAssinatura
from apps.tenants.saas_middleware import limpar_cache_assinatura
from apps.tenants.saas_services import valor_fatura_periodo, preco_mensal_contratado

ESCALOES = [
    {'de': 1, 'ate': 199, 'preco_unidade': 25, 'minimo_mensal': 2500},
    {'de': 200, 'ate': 499, 'preco_unidade': 22, 'minimo_mensal': 5000},
    {'de': 500, 'ate': None, 'preco_unidade': 18, 'minimo_mensal': 11000},
]


class TestValidacao:
    def test_aceita_escaloes_contiguos(self):
        assert P.normalizar_escaloes(ESCALOES)[-1]['ate'] is None

    @pytest.mark.parametrize('mal', [
        [{'de': 2, 'ate': None, 'preco_unidade': 1, 'minimo_mensal': 1}],                       # nao começa em 1
        [{'de': 1, 'ate': 10, 'preco_unidade': 1, 'minimo_mensal': 1}],                         # ultimo com fim
        [{'de': 1, 'ate': 10, 'preco_unidade': 1, 'minimo_mensal': 1},
         {'de': 12, 'ate': None, 'preco_unidade': 1, 'minimo_mensal': 1}],                       # lacuna
        [{'de': 1, 'ate': None, 'preco_unidade': 1, 'minimo_mensal': 1},
         {'de': 2, 'ate': None, 'preco_unidade': 1, 'minimo_mensal': 1}],                        # sem fim no meio
        [{'de': 1, 'ate': None, 'preco_unidade': -1, 'minimo_mensal': 1}],                      # negativo
    ])
    def test_rejeita_escaloes_invalidos(self, mal):
        with pytest.raises(ValueError):
            P.normalizar_escaloes(mal)


class _Pac:
    def __init__(self, escaloes, descontos=None):
        self.escaloes, self.descontos = escaloes, descontos or {}


class TestMensalidade:
    def test_aplica_minimo_quando_tarifa_x_activos_e_menor(self):
        assert P.mensal_por_escaloes(_Pac(ESCALOES), 50) == Decimal('2500.00')     # 50 x 25 = 1250 < 2500

    def test_aplica_tarifa_quando_maior_que_o_minimo(self):
        assert P.mensal_por_escaloes(_Pac(ESCALOES), 150) == Decimal('3750.00')    # 150 x 25
        assert P.mensal_por_escaloes(_Pac(ESCALOES), 300) == Decimal('6600.00')    # 300 x 22

    def test_ultimo_escalao_ou_mais(self):
        assert P.mensal_por_escaloes(_Pac(ESCALOES), 1200) == Decimal('21600.00')  # 1200 x 18

    def test_sem_alunos_cobra_o_minimo_do_primeiro_escalao(self):
        assert P.mensal_por_escaloes(_Pac(ESCALOES), 0) == Decimal('2500.00')

    def test_sem_escaloes_devolve_none(self):
        assert P.mensal_por_escaloes(_Pac([]), 10) is None

    def test_tabela_aplica_desconto_do_periodo(self):
        t = P.tabela_escaloes(_Pac(ESCALOES, {'anual': 10}))
        assert t[0]['periodos']['mensal']['preco_unidade'] == 25.0
        assert t[0]['periodos']['anual']['preco_unidade'] == 270.0                 # 25 x 12 x 0,9


@pytest.mark.django_db
class TestFacturacaoEEndpoint:
    def setup_method(self):
        limpar_cache_assinatura()
        self.hoje = timezone.localdate()
        self.plano = SaasPlano.objects.create(nome='Plano Legado Esc', preco_mensal=Decimal('1000'))
        self.pacote = Pacote.objects.create(codigo='escalonado', nome='Escalonado', preco_mensal=Decimal('900'),
                                            escaloes=ESCALOES, descontos={'mensal': 0, 'trimestral': 0, 'semestral': 0, 'anual': 0})
        self.escola = Escola.objects.create(nome='Escola Esc', nif_cnpj='NIF_ESC_1', email='esc1@sige.edu.mz',
                                            status='ATIVA', pacote=self.pacote, facturar_por_pacote=True)
        self.ass = SaasAssinatura.objects.create(instituicao=self.escola, plano=self.plano, periodicidade='mensal',
                                                 proxima_fatura_em=self.hoje, estado='activa')

    def test_factura_pelos_alunos_activos_do_sistema(self, monkeypatch):
        monkeypatch.setattr(P, 'contar_activos', lambda escola: 300)
        assert preco_mensal_contratado(self.ass) == Decimal('6600.00')
        assert valor_fatura_periodo(self.ass) == Decimal('6600')

    def test_numero_manual_e_ignorado_havendo_alunos_activos(self, monkeypatch):
        monkeypatch.setattr(P, 'contar_activos', lambda escola: 300)
        self.ass.alunos_manual = 1000
        assert preco_mensal_contratado(self.ass) == Decimal('6600.00')

    def test_numero_manual_vale_sem_alunos_activos(self, monkeypatch):
        monkeypatch.setattr(P, 'contar_activos', lambda escola: 0)
        self.ass.alunos_manual = 300
        assert preco_mensal_contratado(self.ass) == Decimal('6600.00')

    def test_sem_alunos_nem_manual_cobra_o_minimo(self, monkeypatch):
        monkeypatch.setattr(P, 'contar_activos', lambda escola: 0)
        assert preco_mensal_contratado(self.ass) == Decimal('2500.00')

    def test_api_valida_guarda_e_simula(self, monkeypatch):
        Usuario.objects.create_user(email='root.esc@sige.co.mz', password='SuperPassword123!', role='SUPERADMIN')
        c = APIClient()
        res = c.post('/api/v1/auth/login/', {'email': 'root.esc@sige.co.mz', 'password': 'SuperPassword123!'}, format='json')
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
        url = f'/api/v1/saas-admin/pacotes/{self.pacote.id}/'

        mal = c.patch(url, {'escaloes': [{'de': 1, 'ate': 10, 'preco_unidade': 1, 'minimo_mensal': 1}]}, format='json')
        assert mal.status_code == 400

        ok = c.patch(url, {'escaloes': ESCALOES, 'unidade_escalao': 'formando'}, format='json')
        assert ok.status_code == 200
        dados = ok.json()['data']
        assert dados['unidade_escalao'] == 'formando' and dados['tabela_escaloes'][1]['periodos']['mensal']['minimo'] == 5000.0

        # Sem escola: vale o número manual
        r = c.get(f'{url}simular/?alunos=50').json()['data']
        assert r['origem'] == 'manual' and r['mensal'] == 2500.0 and r['aplicado_minimo'] is True

        # Com escola que já tem alunos activos: conta o sistema e o manual é ignorado
        monkeypatch.setattr(P, 'contar_activos', lambda escola: 300)
        r = c.get(f'{url}simular/?escola={self.escola.id}&alunos=10').json()['data']
        assert r['origem'] == 'automatico' and r['alunos'] == 300 and r['manual_ignorado'] is True and r['mensal'] == 6600.0
