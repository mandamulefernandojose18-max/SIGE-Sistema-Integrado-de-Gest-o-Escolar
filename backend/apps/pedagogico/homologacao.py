"""Homologação pelo Director da Escola de tudo o que vem do Sector Pedagógico, da Secretaria e das Finanças.

O que fica à espera do Director aparece sozinho (sem ninguém avisar): nomeações de Directores de Classe e de Turma,
horários em rascunho, eventos do calendário propostos, processos de transferência/anulação pendentes e o que as
Finanças registam. Cada item traz o endereço da acção; as nomeações, horários e calendário são decididos aqui, as
transferências e as Finanças pelos endpoints próprios.

Cada decisão (homologar/aprovar ou rejeitar) fica gravada em `DecisaoHomologacao`, SEPARADA por sector de
proveniência: o Director vê quantos e quais decidiu em cada sector e cada sector recebe a resposta (notificação).
"""
from collections import OrderedDict

from django.utils import timezone

from apps.turmas.models import HorarioEscolar, Turma

SECTORES = OrderedDict([('PEDAGOGICO', 'Sector Pedagógico'), ('SECRETARIA', 'Secretaria'), ('FINANCAS', 'Finanças')])
BASE = '/api/v1/pedagogico/homologacao'

NOMES_TIPO = {
    'DIRECTOR_CLASSE': 'Directores de Classe', 'DIRECTOR_TURMA': 'Directores de Turma', 'HORARIO': 'Horários',
    'TRANSACAO': 'Receitas e despesas', 'FOLHA': 'Folha de salários', 'PATRIMONIO': 'Património',
    'DELEGADO': 'Delegados de Disciplina', 'CALENDARIO': 'Calendário escolar', 'TRANSFERENCIA': 'Transferências e anulações',
}
# Quem recebe a resposta do Director: cada perfil só vê o seu sector. A Direcção vê os três.
SECTOR_DO_PERFIL = {'DAP': 'PEDAGOGICO', 'CHEFE_SECRETARIA': 'SECRETARIA', 'SECRETARIA': 'SECRETARIA', 'FINANCEIRO': 'FINANCAS'}
DIRECTORES = frozenset({'SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'})


def _nome(p):
    return f'{p.nome} {p.apelido or ""}'.strip() if p else ''


def _data(d):
    return d.isoformat() if d else None


def _item(sector, tipo, ident, desc, homologar, rejeitar=None, rejeitar_pede_motivo=False):
    titulo, detalhe, proposto_por, data = desc
    return {'sector': sector, 'tipo': tipo, 'id': ident, 'titulo': titulo, 'detalhe': detalhe,
            'proposto_por': proposto_por or '', 'data': _data(data), 'homologar': homologar, 'rejeitar': rejeitar,
            'rejeitar_pede_motivo': rejeitar_pede_motivo}


# ------------------------------------------------------------------------------------------------ descrições
# (título, detalhe, proposto por, data): as mesmas na lista pendente e no registo da decisão.
def _d_director_classe(ano, classe, t0, n):
    return (f'Director de Classe — {classe} ({ano})', f'{_nome(t0.director_classe)} · {n} turma(s)',
            t0.dc_nomeado_por, t0.dc_data_nomeacao)


def _d_director_turma(t):
    return (f'Director de Turma — {t.grau_ano} · {t.nome} ({t.ano_letivo})', f'{_nome(t.director_turma)} · {t.area or "Geral"}',
            t.dt_nomeado_por, t.dt_data_nomeacao)


def _d_delegado(d):
    return (f'Delegado de Disciplina — {d.disciplina_nome} ({d.ano_letivo})', _nome(d.professor), d.nomeado_por, d.created_at)


def _d_horario(t, hs):
    autor = hs[0].elaborado_por
    return (f'Horário — {t.grau_ano} · {t.nome} ({t.ano_letivo})', f'{len(hs)} tempo(s) lectivo(s) em rascunho',
            getattr(autor, 'nome', '') or '', hs[0].updated_at)


def _d_calendario(e):
    return (f'Calendário — {e.titulo}', f'{e.get_tipo_display()} · {e.data_inicio:%d/%m/%Y}',
            getattr(e.criado_por, 'nome', '') or '', e.created_at)


def _d_transferencia(tr):
    aluno = tr.aluno
    return (f'{tr.get_tipo_display()} — {aluno.nome} {aluno.apelido or ""}'.strip(),
            f'Código {aluno.matricula or "—"} · guia {tr.numero_guia_oficial or "a emitir"}',
            getattr(tr.solicitado_por, 'nome', '') or '', tr.data_solicitacao)


def _d_transacao(x):
    return (f'{x.get_tipo_display().split(" ")[0]} — {x.descricao}', f'{x.valor} MZN · {x.categoria} · {x.data:%d/%m/%Y}',
            getattr(x.registado_por, 'nome', '') or '', x.created_at)


def _d_folha(f):
    return (f'Vencimento — {f.funcionario_nome} ({f.mes:02d}/{f.ano})', f'{f.funcionario_cargo} · líquido {f.salario_liquido} MZN',
            getattr(f.processado_por, 'nome', '') or '', f.created_at)


def _d_patrimonio(p):
    return (f'Património — {p.nome} ({p.codigo})', f'{p.quantidade} un · {p.sala_localizacao}',
            getattr(p.registado_por, 'nome', '') or '', p.created_at)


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
        itens.append(_item(
            'PEDAGOGICO', 'DIRECTOR_CLASSE', f'{ano}|{classe}', _d_director_classe(ano, classe, ts[0], len(ts)),
            {'url': f'{BASE}/director-classe/', 'corpo': {'classe': classe, 'ano_letivo': ano, 'decisao': 'HOMOLOGAR'}},
            {'url': f'{BASE}/director-classe/', 'corpo': {'classe': classe, 'ano_letivo': ano, 'decisao': 'REJEITAR'}}))

    # --- Sector Pedagógico: nomeações de Directores de Turma
    for t in sorted(turmas, key=lambda x: (x.ano_letivo, x.grau_ano, x.nome)):
        if t.director_turma_id and t.dt_status_homologacao == 'PENDENTE_HOMOLOGACAO':
            itens.append(_item(
                'PEDAGOGICO', 'DIRECTOR_TURMA', str(t.id), _d_director_turma(t),
                {'url': f'{BASE}/director-turma/', 'corpo': {'turma_id': str(t.id), 'decisao': 'HOMOLOGAR'}},
                {'url': f'{BASE}/director-turma/', 'corpo': {'turma_id': str(t.id), 'decisao': 'REJEITAR'}}))

    # --- Sector Pedagógico: nomeações de Delegados de Disciplina
    from .models import DelegadoDisciplina
    for d in DelegadoDisciplina.objects.filter(escola=escola, estado='PENDENTE_HOMOLOGACAO').select_related('professor').order_by('ano_letivo', 'disciplina_nome'):
        itens.append(_item(
            'PEDAGOGICO', 'DELEGADO', str(d.id), _d_delegado(d),
            {'url': f'{BASE}/delegado/', 'corpo': {'id': str(d.id), 'decisao': 'HOMOLOGAR'}},
            {'url': f'{BASE}/delegado/', 'corpo': {'id': str(d.id), 'decisao': 'REJEITAR'}}))

    # --- Sector Pedagógico: horários em rascunho (um item por turma)
    por_turma = {}
    for h in HorarioEscolar.objects.filter(escola=escola, status_aprovacao='RASCUNHO').select_related('turma', 'elaborado_por'):
        por_turma.setdefault(h.turma_id, []).append(h)
    for tid, hs in por_turma.items():
        itens.append(_item(
            'PEDAGOGICO', 'HORARIO', str(tid), _d_horario(hs[0].turma, hs),
            {'url': f'{BASE}/horarios/', 'corpo': {'turma_id': str(tid), 'decisao': 'HOMOLOGAR'}}))

    # --- Sector Pedagógico: calendário escolar proposto
    from apps.documentos.models import CalendarioEscolar
    for e in CalendarioEscolar.objects.filter(escola=escola, status_aprovacao='PROPOSTO_DAP').select_related('criado_por').order_by('data_inicio'):
        itens.append(_item(
            'PEDAGOGICO', 'CALENDARIO', str(e.id), _d_calendario(e),
            {'url': f'{BASE}/calendario/', 'corpo': {'id': str(e.id), 'decisao': 'HOMOLOGAR'}},
            {'url': f'{BASE}/calendario/', 'corpo': {'id': str(e.id), 'decisao': 'REJEITAR'}}))

    # --- Secretaria: transferências e anulações de matrícula pendentes
    from apps.alunos.models import TransferenciaAnulacao
    for tr in TransferenciaAnulacao.objects.filter(escola=escola, status='PENDENTE').select_related('aluno', 'solicitado_por').order_by('data_solicitacao'):
        itens.append(_item(
            'SECRETARIA', 'TRANSFERENCIA', str(tr.id), _d_transferencia(tr),
            {'url': f'/api/v1/alunos/transferencias/{tr.id}/aprovar/', 'corpo': {}},
            {'url': f'/api/v1/alunos/transferencias/{tr.id}/rejeitar/', 'corpo': {}}, rejeitar_pede_motivo=True))
    # --- Finanças: receitas/despesas, folha de salários e património registados pelo Financeiro
    from apps.pagamentos.models import FolhaSalario, ItemPatrimonio, TransacaoFinanceira
    for x in TransacaoFinanceira.objects.filter(escola=escola, status_aprovacao='PENDENTE').select_related('registado_por').order_by('data'):
        itens.append(_item('FINANCAS', 'TRANSACAO', str(x.id), _d_transacao(x),
                           {'url': f'/api/v1/pagamentos/transacoes/{x.id}/aprovar/', 'corpo': {}}))
    for f in FolhaSalario.objects.filter(escola=escola, status='PROCESSADO_FINANCAS').select_related('processado_por').order_by('ano', 'mes'):
        itens.append(_item('FINANCAS', 'FOLHA', str(f.id), _d_folha(f),
                           {'url': f'/api/v1/pagamentos/folha-salarios/{f.id}/aprovar/', 'corpo': {}}))
    for p in ItemPatrimonio.objects.filter(escola=escola, status_validacao='REGISTADO').select_related('registado_por').order_by('created_at'):
        itens.append(_item('FINANCAS', 'PATRIMONIO', str(p.id), _d_patrimonio(p),
                           {'url': f'/api/v1/pagamentos/patrimonio/{p.id}/homologar/', 'corpo': {}}))
    return itens


def resumo(escola):
    itens = pendentes(escola)
    por_sector = OrderedDict((k, {'id': k, 'nome': n, 'itens': []}) for k, n in SECTORES.items())
    for i in itens:
        por_sector[i['sector']]['itens'].append(i)
    return {'total': len(itens), 'por_sector': {k: len(v['itens']) for k, v in por_sector.items()},
            'sectores': list(por_sector.values())}


# ------------------------------------------------------------------------------------------------ registo das decisões
def registar_decisao(escola, sector, tipo, ref_id, desc, homologado, quem, motivo=''):
    """Grava a decisão do Director, separada por sector. `desc` = (título, detalhe, proposto por, data)."""
    from .models import DecisaoHomologacao
    titulo, detalhe, proposto_por, _data_prop = desc
    return DecisaoHomologacao.objects.create(
        escola=escola, sector=sector, tipo=tipo, ref_id=str(ref_id or '')[:80], titulo=str(titulo)[:255], detalhe=str(detalhe or '')[:500],
        proposto_por=str(proposto_por or '')[:255], decisao='HOMOLOGADO' if homologado else 'REJEITADO',
        decidido_por=str(getattr(quem, 'nome', None) or quem or 'Director da Escola')[:255], motivo=str(motivo or '').strip())


def registar_transferencia(tr, homologado, quem, motivo=''):
    return registar_decisao(tr.escola, 'SECRETARIA', 'TRANSFERENCIA', tr.id, _d_transferencia(tr), homologado, quem, motivo)


def _registar_financas_uma_vez(obj, tipo, desc, quem):
    """Cada item financeiro só tem uma aprovação: repetir o pedido não duplica a resposta às Finanças."""
    from .models import DecisaoHomologacao
    if DecisaoHomologacao.objects.filter(escola=obj.escola, tipo=tipo, ref_id=str(obj.id), decisao='HOMOLOGADO').exists():
        return None
    return registar_decisao(obj.escola, 'FINANCAS', tipo, obj.id, desc, True, quem)


def registar_transacao(x, quem):
    return _registar_financas_uma_vez(x, 'TRANSACAO', _d_transacao(x), quem)


def registar_folha(f, quem):
    return _registar_financas_uma_vez(f, 'FOLHA', _d_folha(f), quem)


def registar_patrimonio(p, quem):
    return _registar_financas_uma_vez(p, 'PATRIMONIO', _d_patrimonio(p), quem)


def registar_calendario(escola, e, homologado, quem, motivo=''):
    return registar_decisao(escola, 'PEDAGOGICO', 'CALENDARIO', e.id, _d_calendario(e), homologado, quem, motivo)


# ------------------------------------------------------------------------------------------------ consulta e respostas
def sector_do_utilizador(user):
    """Sector cujas respostas o utilizador vê: um sector (DAP, Secretaria, Finanças) ou None = todos (Direcção)."""
    role = getattr(user, 'role', '')
    if role in DIRECTORES or getattr(user, 'is_superuser', False):
        return None
    return SECTOR_DO_PERFIL.get(role, '')   # '' = perfil sem acesso


def _visto_em(user):
    from .models import VistoHomologacao
    v = VistoHomologacao.objects.filter(user=user).first()
    return v.visto_em if v else None


def marcar_vistas(user):
    from .models import VistoHomologacao
    VistoHomologacao.objects.update_or_create(user=user, defaults={'visto_em': timezone.now()})


def decididos(escola, user, sector=None, tipo=None, decisao=None, limite=100, offset=0, so_total=False):
    """Decisões já tomadas pelo Director, SEPARADAS por sector (cada sector só vê as suas)."""
    from django.db.models import Count, Q
    from .models import DecisaoHomologacao

    proprio = sector_do_utilizador(user)
    base = DecisaoHomologacao.objects.filter(escola=escola)
    if proprio:
        base = base.filter(sector=proprio)
    elif sector in SECTORES:
        base = base.filter(sector=sector)

    visto = None if not proprio else _visto_em(user)
    novas_qs = base if not proprio else (base.filter(decidido_em__gt=visto) if visto else base)
    novas_n = novas_qs.count() if proprio else 0
    if so_total:
        ultima = novas_qs.order_by('-decidido_em').first() if novas_n else None
        return {'novas': novas_n,
                'homologadas_novas': novas_qs.filter(decisao='HOMOLOGADO').count() if novas_n else 0,
                'rejeitadas_novas': novas_qs.filter(decisao='REJEITADO').count() if novas_n else 0,
                'ultima': _ser(ultima, visto, proprio) if ultima else None}

    # contagens por sector (sem os filtros de tipo/decisão: servem de cabeçalho de cada sector)
    contagens = {k: {'id': k, 'nome': n, 'homologados': 0, 'rejeitados': 0, 'total': 0} for k, n in SECTORES.items()}
    for r in base.values('sector').annotate(h=Count('id', filter=Q(decisao='HOMOLOGADO')), r=Count('id', filter=Q(decisao='REJEITADO'))):
        c = contagens[r['sector']]
        c['homologados'], c['rejeitados'], c['total'] = r['h'], r['r'], r['h'] + r['r']
    sectores = [c for k, c in contagens.items() if not proprio or k == proprio]

    por_tipo = [{'sector': r['sector'], 'tipo': r['tipo'], 'nome': NOMES_TIPO.get(r['tipo'], r['tipo']), 'n': r['n']}
                for r in base.values('sector', 'tipo').annotate(n=Count('id')).order_by('sector', 'tipo')]

    qs = base
    if tipo:
        qs = qs.filter(tipo=tipo)
    if decisao in ('HOMOLOGADO', 'REJEITADO'):
        qs = qs.filter(decisao=decisao)
    total_filtrado = qs.count()
    limite = max(1, min(int(limite or 100), 300))
    itens = [_ser(d, visto, proprio) for d in qs.order_by('-decidido_em')[max(0, int(offset or 0)):max(0, int(offset or 0)) + limite]]
    return {'sectores': sectores, 'por_tipo': por_tipo, 'itens': itens, 'total_filtrado': total_filtrado, 'novas': novas_n,
            'proprio_sector': proprio or '', 'limite': limite}


def _ser(d, visto, proprio):
    return {'id': str(d.id), 'sector': d.sector, 'sector_nome': SECTORES.get(d.sector, d.sector), 'tipo': d.tipo,
            'tipo_nome': NOMES_TIPO.get(d.tipo, d.tipo), 'titulo': d.titulo, 'detalhe': d.detalhe, 'proposto_por': d.proposto_por,
            'decisao': d.decisao, 'decidido_por': d.decidido_por, 'motivo': d.motivo, 'decidido_em': _data(d.decidido_em),
            'nova': bool(proprio and (visto is None or d.decidido_em > visto))}


# ------------------------------------------------------------------------------------------------ decisões
def decidir_director_classe(escola, classe, ano, homologar, quem, motivo=''):
    turmas = list(Turma.objects.filter(escola=escola, grau_ano=classe, ano_letivo=ano, director_classe__isnull=False,
                                       dc_status_homologacao='PENDENTE_HOMOLOGACAO'))
    if not turmas:
        return 0
    desc = _d_director_classe(ano, classe, turmas[0], len(turmas))   # antes de a rejeição limpar o director
    for t in turmas:
        if homologar:
            t.dc_status_homologacao = 'HOMOLOGADO'
            t.dc_homologado_por = quem
            t.dc_data_homologacao = timezone.now()
        else:
            t.director_classe = None  # nomeação recusada: o modelo limpa o estado
        t.save()
    registar_decisao(escola, 'PEDAGOGICO', 'DIRECTOR_CLASSE', f'{ano}|{classe}', desc, homologar, quem, motivo)
    return len(turmas)


def decidir_director_turma(turma, homologar, quem, motivo=''):
    if turma.dt_status_homologacao != 'PENDENTE_HOMOLOGACAO' or not turma.director_turma_id:
        return False
    desc = _d_director_turma(turma)
    if homologar:
        turma.dt_status_homologacao = 'HOMOLOGADO'
        turma.dt_homologado_por = quem
        turma.dt_data_homologacao = timezone.now()
    else:
        turma.director_turma = None
    turma.save()
    registar_decisao(turma.escola, 'PEDAGOGICO', 'DIRECTOR_TURMA', turma.id, desc, homologar, quem, motivo)
    return True


def decidir_delegado(escola, delegado_id, homologar, quem, motivo=''):
    from .models import DelegadoDisciplina
    d = DelegadoDisciplina.objects.filter(id=delegado_id, escola=escola, estado='PENDENTE_HOMOLOGACAO').select_related('professor').first()
    if not d:
        return False
    desc = _d_delegado(d)
    if homologar:
        d.estado, d.homologado_por, d.data_homologacao = 'HOMOLOGADO', quem, timezone.now()
        d.save()
    else:
        d.delete()  # nomeação recusada
    registar_decisao(escola, 'PEDAGOGICO', 'DELEGADO', delegado_id, desc, homologar, quem, motivo)
    return True


def homologar_horarios(escola, turma_id, user):
    qs = list(HorarioEscolar.objects.filter(escola=escola, turma_id=turma_id, status_aprovacao='RASCUNHO')
              .select_related('turma', 'elaborado_por'))
    if not qs:
        return 0
    desc = _d_horario(qs[0].turma, qs)
    from apps.turmas.horarios_servico import publicar
    publicar(escola, [qs[0].turma_id], user)  # o rascunho substitui o vigente e avisa os portais
    registar_decisao(escola, 'PEDAGOGICO', 'HORARIO', turma_id, desc, True, user)
    return len(qs)
