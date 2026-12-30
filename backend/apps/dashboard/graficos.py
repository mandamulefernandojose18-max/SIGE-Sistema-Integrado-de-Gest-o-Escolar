"""Gráficos do Dashboard de cada portal (skill `dashboard-portais`).

Só registos reais e categorias limitadas (classes, meses, trimestres, estados, disciplinas do aluno): a altura do ecrã
não cresce com o número de alunos ou de turmas. Usa o mesmo âmbito por perfil dos indicadores (`Contexto`).
"""
import logging
import re
from datetime import timedelta

from django.db.models import Avg, Count, Q, Sum

logger = logging.getLogger(__name__)

MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']
TRIMESTRES = [('1_TRIMESTRE', '1.º Trimestre'), ('2_TRIMESTRE', '2.º Trimestre'), ('3_TRIMESTRE', '3.º Trimestre')]


def _grafico(tipo, titulo, rotulos, series, moeda=False, **extra):
    """tipo decide o desenho no ecrã: 'barras' (comparar), 'partes' (repartição de um total),
    'positivas' (positivas/negativas por período), 'notas' (médias 0–20) e 'meses' (evolução). series: [(nome, [valores])]."""
    return {'tipo': tipo, 'titulo': titulo, 'rotulos': rotulos, 'series': [{'nome': n, 'dados': d} for n, d in series],
            'moeda': moeda, **extra}


def _por_estado(titulo, qs, campo, estados, destaque='total', unidade='registos'):
    """estados: [(valor, rótulo, tom)] com tom em 'ok', 'aviso', 'info', 'mau' ou 'neutro'."""
    contagem = dict(qs.values_list(campo).annotate(n=Count('id')))
    return _grafico('partes', titulo, [r for _, r, _ in estados], [('Registos', [contagem.get(k, 0) for k, _, _ in estados])],
                    tons=[tom for _, _, tom in estados], destaque=destaque, unidade=unidade)


def _por_mes(qs, campo_data, campo_valor):
    totais = dict(qs.values_list(f'{campo_data}__month').annotate(s=Sum(campo_valor)))
    return [float(totais.get(m) or 0) for m in range(1, 13)]


def g_alunos_classe(c):
    contagem = dict(c.alunos.values_list('turma__grau_ano').annotate(n=Count('id')))

    def ordem(classe):
        numero = re.search(r'\d+', classe or '')
        return (classe is None, int(numero.group()) if numero else 999, classe or '')

    classes = sorted(contagem, key=ordem)
    return _grafico('barras', 'Alunos por classe', [k or 'Sem turma' for k in classes],
                    [('Alunos', [contagem[k] for k in classes])], unidade='alunos')


def g_genero(c):
    contagem = dict(c.alunos.values_list('genero').annotate(n=Count('id')))
    return _grafico('partes', 'Alunos por género', ['Homens', 'Mulheres'],
                    [('Alunos', [contagem.get('M', 0), contagem.get('F', 0)])], tons=['ok', 'aviso'], destaque='total', unidade='alunos')


def g_aproveitamento(c):
    linhas = c.notas.filter(media_final__isnull=False).values('periodo').annotate(
        boas=Count('id', filter=Q(media_final__gte=10)), mas=Count('id', filter=Q(media_final__lt=10)))
    mapa = {li['periodo']: li for li in linhas}
    return _grafico('positivas', 'Aproveitamento por trimestre', [r for _, r in TRIMESTRES], [
        ('Positivas', [mapa.get(k, {}).get('boas', 0) for k, _ in TRIMESTRES]),
        ('Negativas', [mapa.get(k, {}).get('mas', 0) for k, _ in TRIMESTRES])])


def g_presencas(c):
    qs = c.da_escola('alunos', 'PresencaAluno', data__year=c.ano_civil)
    if c.e_professor:
        qs = qs.filter(turma_id__in=c.alocacoes.values('turma_id'), disciplina_id__in=c.alocacoes.values('disciplina_id'))
    elif c.e_aluno:
        qs = c.do_ambito(qs)
    return _por_estado('Presenças e faltas', qs, 'status', [
        ('PRESENTE', 'Presenças', 'ok'), ('ATRASO', 'Atrasos', 'aviso'), ('FALTA_JUSTIFICADA', 'Faltas justificadas', 'info'),
        ('FALTA_INJUSTIFICADA', 'Faltas injustificadas', 'mau')], destaque='primeiro')


def g_transferencias(c):
    return _por_estado('Transferências e anulações por estado',
                       c.da_escola('alunos', 'TransferenciaAnulacao', data_solicitacao__year=c.ano_civil), 'status',
                       [('PENDENTE', 'Pendentes', 'aviso'), ('APROVADO', 'Aprovadas', 'ok'), ('REJEITADO', 'Rejeitadas', 'mau'),
                        ('CANCELADO', 'Canceladas', 'neutro')], unidade='pedidos')


def g_inscricoes(c):
    return _por_estado('Inscrições online por estado', c.da_escola('alunos', 'PedidoInscricao',
                       ano_letivo=c.escola.ano_das_inscricoes if c.ano == c.escola.anos_das_inscricoes[0] else c.ano), 'estado',
                       [('PENDENTE', 'Pendentes', 'aviso'), ('APROVADO', 'Aprovadas', 'ok'), ('REJEITADO', 'Rejeitadas', 'mau')],
                       unidade='pedidos')


def g_financas_mes(c):
    qs = c.pagamentos
    return _grafico('meses', 'Propinas por mês', MESES, [
        ('Recebido', _por_mes(qs.filter(status='PAGO'), 'data_vencimento', 'valor_pago')),
        ('Por receber', _por_mes(qs.filter(status__in=['PENDENTE', 'ATRASADO']), 'data_vencimento', 'valor'))],
        moeda=True)


def g_pagamentos_estado(c):
    return _por_estado('Cobranças por estado', c.pagamentos, 'status', [
        ('PAGO', 'Pagas', 'ok'), ('PENDENTE', 'Pendentes', 'aviso'), ('ATRASADO', 'Atrasadas', 'mau'),
        ('CANCELADO', 'Canceladas', 'neutro')], unidade='cobranças')


def g_receitas_despesas(c):
    qs = c.da_escola('pagamentos', 'TransacaoFinanceira', data__year=c.ano_civil, status_aprovacao='APROVADO_DIRECTOR')
    return _grafico('meses', 'Receitas e despesas aprovadas', MESES, [
        ('Receitas', _por_mes(qs.filter(tipo='RECEITA'), 'data', 'valor')),
        ('Despesas', _por_mes(qs.filter(tipo='DESPESA'), 'data', 'valor'))], moeda=True)


def g_notas_disciplina(c):
    """Portal do aluno: média por disciplina, só com os trimestres que a Direcção publicou."""
    notas = c.notas_publicadas()
    linhas = [] if notas is None else list(
        notas.values('disciplina__nome').annotate(media=Avg('media_final')).order_by('disciplina__nome'))
    return _grafico('notas', 'Média por disciplina', [li['disciplina__nome'] for li in linhas],
                    [('Média', [round(float(li['media']), 1) for li in linhas])])


def g_escolas(c):
    from .sintese import modelo
    return _por_estado('Instituições por estado', modelo('tenants', 'Escola').objects.all(), 'status', [
        ('ATIVA', 'Activas', 'ok'), ('PENDENTE', 'Pendentes', 'aviso'), ('EXPIRADA', 'Expiradas', 'mau'),
        ('SUSPENSA', 'Suspensas', 'neutro')], unidade='instituições')


def g_faturas(c):
    from .sintese import modelo
    return _por_estado('Faturas SaaS por estado', modelo('tenants', 'SaasFatura').objects.all(), 'estado', [
        ('paga', 'Pagas', 'ok'), ('paga_parcial', 'Pagas em parte', 'info'), ('aberta', 'Abertas', 'aviso'),
        ('em_atraso', 'Em atraso', 'mau'), ('anulada', 'Anuladas', 'neutro')], unidade='faturas')


def g_acessos(c):
    from .sintese import modelo
    dias = [c.hoje - timedelta(days=n) for n in range(6, -1, -1)]
    acessos = modelo('accounts', 'LogAcesso').objects
    return _grafico('barras', 'Acessos nos últimos 7 dias', [d.strftime('%d/%m') for d in dias],
                    [('Acessos', [acessos.filter(created_at__date=d).count() for d in dias])], unidade='acessos')


def g_plano_alunos(c):
    """Plano guardado a partir do ano: alunos actuais e previstos por classe."""
    p = c.da_escola('percurso', 'PlanoAlunos', ano_base=c.ano).first()
    linhas = (p.resultado or {}).get('classes', []) if p else []
    return _grafico('barras', 'Previsão de alunos do ano seguinte', [li['classe'] for li in linhas],
                    [('Actual', [li['actual'] for li in linhas]), ('Previsto', [li['total'] for li in linhas])], unidade='alunos')


_GESTAO = [g_alunos_classe, g_genero, g_aproveitamento, g_presencas, g_financas_mes, g_receitas_despesas, g_inscricoes, g_plano_alunos]

GRAFICOS = {
    'painel-superadmin': [g_escolas, g_faturas, g_acessos],
    'painel-direcao': _GESTAO,
    'painel-escola': _GESTAO,
    'painel-pedagogico': [g_alunos_classe, g_genero, g_aproveitamento, g_presencas],
    'painel-secretaria': [g_alunos_classe, g_genero, g_transferencias, g_presencas, g_inscricoes],
    'painel-professor': [g_genero, g_aproveitamento, g_presencas],
    'painel-aluno': [g_notas_disciplina, g_presencas, g_pagamentos_estado],
    'painel-financeiro': [g_financas_mes, g_pagamentos_estado, g_receitas_despesas, g_inscricoes],
}


def graficos(contexto):
    """(lista de gráficos, nomes dos que falharam) — uma falha num gráfico não derruba o Dashboard."""
    saida, falhas = [], []
    for construir in GRAFICOS[contexto.painel]:
        nome = construir.__name__[2:]
        try:
            saida.append({'id': nome, **construir(contexto)})
        except Exception:
            logger.exception('Dashboard: falhou o gráfico %s (%s)', nome, contexto.painel)
            falhas.append('grafico:' + nome)
    return saida, falhas
