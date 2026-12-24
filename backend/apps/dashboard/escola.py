"""Dashboard do Super Admin, por instituição: utilizadores por perfil e pagamentos da assinatura do sistema.

Só o Super Admin. Devolve contagens e somas; das faturas e dos pagamentos apenas os últimos (a altura não cresce).
"""
from django.db.models import Count, Q

from .sintese import modelo

ULTIMOS = 6

PERFIS = [
    ('Alunos', ['ALUNO']), ('Encarregados', ['ENCARREGADO']), ('Professores', ['PROFESSOR']),
    ('Direcção', ['ADMIN_ESCOLA', 'DIRECTOR_ESCOLA']), ('Sector Pedagógico', ['DAP']),
    ('Secretaria', ['CHEFE_SECRETARIA', 'SECRETARIA']), ('Finanças', ['FINANCEIRO']),
]


def _data(valor):
    return valor.strftime('%d/%m/%Y') if valor else ''


def _utilizadores(escola):
    linhas = modelo('accounts', 'Usuario').objects.filter(escola=escola).values('role').annotate(
        activos=Count('id', filter=Q(ativo=True)), inactivos=Count('id', filter=Q(ativo=False)))
    por_role = {li['role']: li for li in linhas}
    return [{'perfil': nome,
             'activos': sum(por_role.get(r, {}).get('activos', 0) for r in roles),
             'inactivos': sum(por_role.get(r, {}).get('inactivos', 0) for r in roles)} for nome, roles in PERFIS]


def _assinatura(escola):
    from apps.tenants.saas_services import preco_mensal_contratado, valor_fatura_periodo
    ass = modelo('tenants', 'SaasAssinatura').objects.filter(instituicao=escola).select_related('plano').order_by('-data_inicio').first()
    if not ass:
        return None
    return {'plano': escola.pacote.nome if escola.pacote_id else ass.plano.nome, 'estado': ass.get_estado_display(),
            'periodicidade': ass.get_periodicidade_display(), 'mensalidade': float(preco_mensal_contratado(ass) or 0),
            'valor_periodo': float(valor_fatura_periodo(ass) or 0), 'desde': _data(ass.data_inicio),
            'proxima_fatura': _data(ass.proxima_fatura_em)}


def resumo_da_escola(escola):
    faturas = list(modelo('tenants', 'SaasFatura').objects.filter(instituicao=escola).order_by('-data_abertura', '-created_at'))
    validas = [f for f in faturas if f.estado != 'anulada']
    facturado = sum(f.valor + f.multa_aplicada for f in validas)
    pago = sum(f.valor_pago for f in validas)
    divida = sum(max(f.valor + f.multa_aplicada - f.valor_pago, 0) for f in validas)
    pagamentos = modelo('tenants', 'SaasPagamento').objects.filter(instituicao=escola).select_related('fatura').order_by('-criado_em')
    contrato = escola.assinaturas.order_by('-data_fim').first()
    return {
        'escola': {'nome': escola.nome, 'codigo': escola.codigo_escola or '', 'estado': escola.status,
                   'provincia': escola.provincia or ''},
        'alunos_matriculados': modelo('alunos', 'Aluno').objects.filter(escola=escola, status='ATIVO').count(),
        'professores_activos': modelo('professores', 'Professor').objects.filter(escola=escola, ativo=True).count(),
        'utilizadores': _utilizadores(escola),
        'assinatura': _assinatura(escola),
        'contrato': {'validade': _data(contrato.data_fim), 'valor': float(contrato.valor or 0)} if contrato else None,
        'totais': {'facturado': float(facturado), 'pago': float(pago), 'divida': float(divida), 'faturas': len(validas)},
        'faturas': [{'numero': f.numero_fatura, 'periodo': f'{_data(f.periodo_inicio)} – {_data(f.periodo_fim)}',
                     'valor': float(f.valor + f.multa_aplicada), 'pago': float(f.valor_pago), 'limite': _data(f.data_limite),
                     'estado': f.get_estado_display(), 'atraso': f.estado == 'em_atraso'} for f in faturas[:ULTIMOS]],
        'pagamentos': [{'data': _data(p.criado_em), 'metodo': p.get_metodo_display(), 'referencia': p.referencia,
                        'valor': float(p.valor), 'fatura': p.fatura.numero_fatura, 'estado': p.get_estado_display()}
                       for p in pagamentos[:ULTIMOS]],
    }
