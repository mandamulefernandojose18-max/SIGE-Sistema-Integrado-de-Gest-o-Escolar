"""Homologação pelo Director da Escola de tudo o que vem do Sector Pedagógico e da Secretaria.

O que fica à espera do Director aparece sozinho (sem ninguém avisar): nomeações de Directores de Classe e de Turma,
horários em rascunho, eventos do calendário propostos e processos de transferência/anulação pendentes.
Cada item traz o endereço da acção; as nomeações, horários e calendário são decididos aqui, as transferências pelo
endpoint próprio (que valida a quitação e emite a guia).
"""
from collections import OrderedDict

from django.utils import timezone

from apps.turmas.models import HorarioEscolar, Turma

SECTORES = OrderedDict([('PEDAGOGICO', 'Sector Pedagógico'), ('SECRETARIA', 'Secretaria'), ('FINANCAS', 'Finanças')])
BASE = '/api/v1/pedagogico/homologacao'


def _nome(p):
    return f'{p.nome} {p.apelido or ""}'.strip() if p else ''


def _data(d):
    return d.isoformat() if d else None


def _item(sector, tipo, ident, titulo, detalhe, proposto_por, data, homologar, rejeitar=None, rejeitar_pede_motivo=False):
    return {'sector': sector, 'tipo': tipo, 'id': ident, 'titulo': titulo, 'detalhe': detalhe,
            'proposto_por': proposto_por or '', 'data': _data(data), 'homologar': homologar, 'rejeitar': rejeitar,
            'rejeitar_pede_motivo': rejeitar_pede_motivo}


def pendentes(escola):
    """Lista plana de tudo o que aguarda a homologação do Director nesta escola."""
    itens = []

    # --- Sector Pedagógico: nomeações de Directores de Classe (uma por classe e professor)
    turmas = list(Turma.objects.filter(escola=escola).select_related('director_turma', 'director_classe'))
    dc = {}
    for t in turmas:
        if t.director_classe_id and t.dc_status_homologacao == 'PENDENTE_HOMOLOGACAO':
            dc.setdefault((t.ano_letivo, t.grau_ano, t.director_classe_id), []).append(t)
    for (ano, classe, _pid), ts in sorted(dc.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        t0 = ts[0]
        itens.append(_item(
            'PEDAGOGICO', 'DIRECTOR_CLASSE', f'{ano}|{classe}', f'Director de Classe — {classe} ({ano})',
            f'{_nome(t0.director_classe)} · {len(ts)} turma(s)', t0.dc_nomeado_por, t0.dc_data_nomeacao,
            {'url': f'{BASE}/director-classe/', 'corpo': {'classe': classe, 'ano_letivo': ano, 'decisao': 'HOMOLOGAR'}},
            {'url': f'{BASE}/director-classe/', 'corpo': {'classe': classe, 'ano_letivo': ano, 'decisao': 'REJEITAR'}}))

    # --- Sector Pedagógico: nomeações de Directores de Turma
    for t in sorted(turmas, key=lambda x: (x.ano_letivo, x.grau_ano, x.nome)):
        if t.director_turma_id and t.dt_status_homologacao == 'PENDENTE_HOMOLOGACAO':
            itens.append(_item(
                'PEDAGOGICO', 'DIRECTOR_TURMA', str(t.id), f'Director de Turma — {t.grau_ano} · {t.nome} ({t.ano_letivo})',
                f'{_nome(t.director_turma)} · {t.area or "Geral"}', t.dt_nomeado_por, t.dt_data_nomeacao,
                {'url': f'{BASE}/director-turma/', 'corpo': {'turma_id': str(t.id), 'decisao': 'HOMOLOGAR'}},
                {'url': f'{BASE}/director-turma/', 'corpo': {'turma_id': str(t.id), 'decisao': 'REJEITAR'}}))

    # --- Sector Pedagógico: nomeações de Delegados de Disciplina
    from .models import DelegadoDisciplina
    for d in DelegadoDisciplina.objects.filter(escola=escola, estado='PENDENTE_HOMOLOGACAO').select_related('professor').order_by('ano_letivo', 'disciplina_nome'):
        itens.append(_item(
            'PEDAGOGICO', 'DELEGADO', str(d.id), f'Delegado de Disciplina — {d.disciplina_nome} ({d.ano_letivo})',
            _nome(d.professor), d.nomeado_por, d.created_at,
            {'url': f'{BASE}/delegado/', 'corpo': {'id': str(d.id), 'decisao': 'HOMOLOGAR'}},
            {'url': f'{BASE}/delegado/', 'corpo': {'id': str(d.id), 'decisao': 'REJEITAR'}}))

    # --- Sector Pedagógico: horários em rascunho (um item por turma)
    por_turma = {}
    for h in HorarioEscolar.objects.filter(escola=escola, status_aprovacao='RASCUNHO').select_related('turma', 'elaborado_por'):
        por_turma.setdefault(h.turma_id, []).append(h)
    for tid, hs in por_turma.items():
        t = hs[0].turma
        autor = hs[0].elaborado_por
        itens.append(_item(
            'PEDAGOGICO', 'HORARIO', str(tid), f'Horário — {t.grau_ano} · {t.nome} ({t.ano_letivo})',
            f'{len(hs)} tempo(s) lectivo(s) em rascunho', getattr(autor, 'nome', '') or '', hs[0].updated_at,
            {'url': f'{BASE}/horarios/', 'corpo': {'turma_id': str(tid), 'decisao': 'HOMOLOGAR'}}))

    # --- Sector Pedagógico: calendário escolar proposto
    from apps.documentos.models import CalendarioEscolar
    for e in CalendarioEscolar.objects.filter(escola=escola, status_aprovacao='PROPOSTO_DAP').select_related('criado_por').order_by('data_inicio'):
        itens.append(_item(
            'PEDAGOGICO', 'CALENDARIO', str(e.id), f'Calendário — {e.titulo}',
            f'{e.get_tipo_display()} · {e.data_inicio:%d/%m/%Y}', getattr(e.criado_por, 'nome', '') or '', e.created_at,
            {'url': f'{BASE}/calendario/', 'corpo': {'id': str(e.id), 'decisao': 'HOMOLOGAR'}},
            {'url': f'{BASE}/calendario/', 'corpo': {'id': str(e.id), 'decisao': 'REJEITAR'}}))

    # --- Secretaria: transferências e anulações de matrícula pendentes
    from apps.alunos.models import TransferenciaAnulacao
    for tr in TransferenciaAnulacao.objects.filter(escola=escola, status='PENDENTE').select_related('aluno').order_by('data_solicitacao'):
        aluno = tr.aluno
        itens.append(_item(
            'SECRETARIA', 'TRANSFERENCIA', str(tr.id), f'{tr.get_tipo_display()} — {aluno.nome} {aluno.apelido or ""}'.strip(),
            f'Código {aluno.matricula or "—"} · guia {tr.numero_guia_oficial or "a emitir"}', '', tr.data_solicitacao,
            {'url': f'/api/v1/alunos/transferencias/{tr.id}/aprovar/', 'corpo': {}},
            {'url': f'/api/v1/alunos/transferencias/{tr.id}/rejeitar/', 'corpo': {}}, rejeitar_pede_motivo=True))
    # --- Finanças: receitas/despesas, folha de salários e património registados pelo Financeiro
    from apps.pagamentos.models import FolhaSalario, ItemPatrimonio, TransacaoFinanceira
    for x in TransacaoFinanceira.objects.filter(escola=escola, status_aprovacao='PENDENTE').select_related('registado_por').order_by('data'):
        itens.append(_item(
            'FINANCAS', 'TRANSACAO', str(x.id), f'{x.get_tipo_display().split(" ")[0]} — {x.descricao}',
            f'{x.valor} MT · {x.categoria} · {x.data:%d/%m/%Y}', getattr(x.registado_por, 'nome', '') or '', x.created_at,
            {'url': f'/api/v1/pagamentos/transacoes/{x.id}/aprovar/', 'corpo': {}}))
    for f in FolhaSalario.objects.filter(escola=escola, status='PROCESSADO_FINANCAS').select_related('processado_por').order_by('ano', 'mes'):
        itens.append(_item(
            'FINANCAS', 'FOLHA', str(f.id), f'Vencimento — {f.funcionario_nome} ({f.mes:02d}/{f.ano})',
            f'{f.funcionario_cargo} · líquido {f.salario_liquido} MT', getattr(f.processado_por, 'nome', '') or '', f.created_at,
            {'url': f'/api/v1/pagamentos/folha-salarios/{f.id}/aprovar/', 'corpo': {}}))
    for p in ItemPatrimonio.objects.filter(escola=escola, status_validacao='REGISTADO').select_related('registado_por').order_by('created_at'):
        itens.append(_item(
            'FINANCAS', 'PATRIMONIO', str(p.id), f'Património — {p.nome} ({p.codigo})',
            f'{p.quantidade} un · {p.sala_localizacao}', getattr(p.registado_por, 'nome', '') or '', p.created_at,
            {'url': f'/api/v1/pagamentos/patrimonio/{p.id}/homologar/', 'corpo': {}}))
    return itens


def resumo(escola):
    itens = pendentes(escola)
    por_sector = OrderedDict((k, {'id': k, 'nome': n, 'itens': []}) for k, n in SECTORES.items())
    for i in itens:
        por_sector[i['sector']]['itens'].append(i)
    return {'total': len(itens), 'por_sector': {k: len(v['itens']) for k, v in por_sector.items()},
            'sectores': list(por_sector.values())}


# ------------------------------------------------------------------------------------------------ decisões
def decidir_director_classe(escola, classe, ano, homologar, quem):
    turmas = list(Turma.objects.filter(escola=escola, grau_ano=classe, ano_letivo=ano, director_classe__isnull=False,
                                       dc_status_homologacao='PENDENTE_HOMOLOGACAO'))
    for t in turmas:
        if homologar:
            t.dc_status_homologacao = 'HOMOLOGADO'
            t.dc_homologado_por = quem
            t.dc_data_homologacao = timezone.now()
        else:
            t.director_classe = None  # nomeação recusada: o modelo limpa o estado
        t.save()
    return len(turmas)


def decidir_director_turma(turma, homologar, quem):
    if turma.dt_status_homologacao != 'PENDENTE_HOMOLOGACAO' or not turma.director_turma_id:
        return False
    if homologar:
        turma.dt_status_homologacao = 'HOMOLOGADO'
        turma.dt_homologado_por = quem
        turma.dt_data_homologacao = timezone.now()
    else:
        turma.director_turma = None
    turma.save()
    return True


def decidir_delegado(escola, delegado_id, homologar, quem):
    from .models import DelegadoDisciplina
    d = DelegadoDisciplina.objects.filter(id=delegado_id, escola=escola, estado='PENDENTE_HOMOLOGACAO').first()
    if not d:
        return False
    if homologar:
        d.estado, d.homologado_por, d.data_homologacao = 'HOMOLOGADO', quem, timezone.now()
        d.save()
    else:
        d.delete()  # nomeação recusada
    return True


def homologar_horarios(escola, turma_id, user):
    qs = HorarioEscolar.objects.filter(escola=escola, turma_id=turma_id, status_aprovacao='RASCUNHO')
    n = 0
    for h in qs:
        h.status_aprovacao = 'APROVADO'
        h.aprovado_por = user
        h.save()
        n += 1
    return n
