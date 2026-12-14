"""Totais financeiros das propinas: pago/liquidado, pendente (ainda não vencido) e em atraso.

O estado gravado raramente chega a ATRASADO (nenhuma rotina o marca), por isso o atraso é
calculado pela data de vencimento: uma cobrança PENDENTE (ou ATRASADO) cujo vencimento já passou
está em atraso. Cobranças CANCELADO nunca entram nos totais.
"""
from decimal import Decimal

from django.db.models import Case, Count, DecimalField, F, Q, Sum, Value, When
from django.utils import timezone

ZERO = Decimal('0.00')
_DEC = DecimalField(max_digits=14, decimal_places=2)


def filtrar_por_ano(qs, ano):
    """Mesmo critério de ano lectivo usado na listagem de pagamentos."""
    if not ano or str(ano).upper() == 'TODOS':
        return qs
    filtro = Q(aluno__turma__ano_letivo=ano) | Q(aluno__ano_ingresso=ano)
    try:
        filtro |= Q(data_vencimento__year=int(ano))
    except (TypeError, ValueError):
        pass
    return qs.filter(filtro)


def _soma(cond, campo):
    return Sum(Case(When(cond, then=F(campo)), default=Value(ZERO), output_field=_DEC))


def _cnt(cond):
    return Count('id', filter=cond)


def resumo_propinas(qs, agora=None):
    """Devolve os totais (Decimal) e as contagens de um queryset de Pagamento."""
    agora = agora or timezone.now()
    qs = qs.exclude(status='CANCELADO')

    pago = Q(status='PAGO')
    aberto = Q(status__in=['PENDENTE', 'ATRASADO'])
    atraso = Q(status='ATRASADO') | (Q(status='PENDENTE') & Q(data_vencimento__lt=agora))
    a_vencer = Q(status='PENDENTE') & Q(data_vencimento__gte=agora)
    pago_com_valor = pago & Q(valor_pago__gt=0)

    agg = qs.aggregate(
        pago_v=_soma(pago_com_valor, 'valor_pago'),
        pago_sem_valor=_soma(pago & ~Q(valor_pago__gt=0), 'valor'),
        atraso_v=_soma(atraso, 'valor'),
        vencer_v=_soma(a_vencer & ~Q(status='ATRASADO'), 'valor'),
        faturado_v=Sum('valor'),
        n_total=Count('id'),
        n_pago=_cnt(pago),
        n_atraso=_cnt(atraso),
        n_vencer=_cnt(a_vencer),
        n_aberto=_cnt(aberto),
    )
    total_pago = (agg['pago_v'] or ZERO) + (agg['pago_sem_valor'] or ZERO)
    total_atraso = agg['atraso_v'] or ZERO
    total_pendente = agg['vencer_v'] or ZERO
    total_em_aberto = total_atraso + total_pendente
    base = total_pago + total_em_aberto
    taxa_cobranca = round(float(total_pago) / float(base) * 100, 1) if base > 0 else 0.0
    alunos_em_atraso = qs.filter(atraso).values('aluno_id').distinct().count()

    return {
        'total_pago': total_pago,
        'total_pendente': total_pendente,
        'total_em_atraso': total_atraso,
        'total_em_aberto': total_em_aberto,
        'total_faturado': agg['faturado_v'] or ZERO,
        'qtd_total': agg['n_total'],
        'qtd_pagas': agg['n_pago'],
        'qtd_pendentes': agg['n_vencer'],
        'qtd_em_atraso': agg['n_atraso'],
        'alunos_em_atraso': alunos_em_atraso,
        'taxa_cobranca': taxa_cobranca,
        'taxa_inadimplencia': round(100.0 - taxa_cobranca, 1) if base > 0 else 0.0,
    }


def historico_por_mes(qs, agora=None):
    """Recebido e em dívida por mês de referência (dados reais, ordenados cronologicamente)."""
    agora = agora or timezone.now()
    qs = qs.exclude(status='CANCELADO')
    linhas = qs.values('mes_referencia').annotate(
        recebido=_soma(Q(status='PAGO', valor_pago__gt=0), 'valor_pago'),
        recebido_sem_valor=_soma(Q(status='PAGO') & ~Q(valor_pago__gt=0), 'valor'),
        pendente=_soma(Q(status='PENDENTE', data_vencimento__gte=agora), 'valor'),
        atrasado=_soma(Q(status='ATRASADO') | Q(status='PENDENTE', data_vencimento__lt=agora), 'valor'),
    ).order_by('mes_referencia')
    return [{
        'mes': l['mes_referencia'],
        'recebido': float((l['recebido'] or ZERO) + (l['recebido_sem_valor'] or ZERO)),
        'pendente': float(l['pendente'] or ZERO),
        'atrasado': float(l['atrasado'] or ZERO),
    } for l in linhas]
