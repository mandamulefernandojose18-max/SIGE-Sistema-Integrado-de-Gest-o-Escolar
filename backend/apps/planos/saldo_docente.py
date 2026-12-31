"""Saldo de planos de um docente: comprados (pagamentos confirmados) menos usados."""
from datetime import timedelta

from django.db.models import Q, Sum
from django.utils import timezone

# Uma geração que o servidor não terminou (reinício, falha) deixa de ficar «a gerar» para sempre
PRAZO_GERACAO = timedelta(minutes=20)


def a_gerar(docente):
    return docente.planos.filter(estado='A_GERAR', updated_at__gt=timezone.now() - PRAZO_GERACAO)


def saldo(docente):
    """Um plano só conta quando sai (ou enquanto está a ser feito): o que falha não se cobra."""
    comprados = docente.pagamentos.filter(estado='confirmado').aggregate(t=Sum('n_planos'))['t'] or 0
    usados = docente.planos.filter(
        Q(estado='PRONTO') | Q(estado='A_GERAR', updated_at__gt=timezone.now() - PRAZO_GERACAO)).count()
    return {'comprados': comprados, 'usados': usados, 'disponiveis': max(0, comprados - usados)}
