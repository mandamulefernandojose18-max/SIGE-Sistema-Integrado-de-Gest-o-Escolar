"""Escola de teste com todas as formas de pagamento configuradas (sem isso nada se liquida)."""
from apps.pagamentos.models import ContasPagamentoEscola


def configurar_formas(escola):
    ContasPagamentoEscola.objects.update_or_create(escola=escola, defaults={
        'numerario_aceita': True, 'pos_aceita': True, 'mpesa_numero': '840000000', 'mpesa_titular': 'Teste',
        'emola_numero': '860000000', 'emola_titular': 'Teste',
        'bancos': [{'banco': 'Banco de Teste', 'conta': '1', 'nib': '', 'titular': 'Teste'}]})
