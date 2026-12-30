"""Regras dos horários: configuração dos turnos, carga real, verificação, geração, publicação e grelhas."""
import datetime as dt
from collections import defaultdict

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.alunos.estatistica_inicio_ano import _disciplinas_da_turma
from apps.professores.models import AlocacaoDocente, Professor

from . import horarios_avisos as avisos
from . import horarios_motor as motor
from .models import (ConfiguracaoHorario, HorarioEscolar, IndisponibilidadeProfessor, RegraBlocosHorario,
                     Turma)

DIAS = {1: 'Segunda-feira', 2: 'Terça-feira', 3: 'Quarta-feira', 4: 'Quinta-feira', 5: 'Sexta-feira', 6: 'Sábado'}
TURNOS = {'MANHA': 'Manhã', 'TARDE': 'Tarde', 'NOITE': 'Noite'}
APROVADO, RASCUNHO = 'APROVADO', 'RASCUNHO'
# Valores iniciais editáveis pela escola (enquanto não grava a sua configuração).
PADRAO = {
    'MANHA': {'hora_inicio': '07:00', 'duracao_minutos': 45, 'tempos_por_dia': 7, 'intervalos': [5, 15, 5, 5, 5, 5]},
    'TARDE': {'hora_inicio': '13:00', 'duracao_minutos': 45, 'tempos_por_dia': 7, 'intervalos': [5, 15, 5, 5, 5, 5]},
    'NOITE': {'hora_inicio': '18:30', 'duracao_minutos': 40, 'tempos_por_dia': 6, 'intervalos': [0, 10, 0, 0, 0]},
}
MAX_TEMPOS_SEMANA_DISCIPLINA = 12  # acima disto a carga gravada não é semanal (ex.: 60 = anual)


def normalizar_turno(turno):
    t = str(turno or '').strip().upper()
    if t.startswith('TARDE') or t == 'VESPERTINO':
        return 'TARDE'
    if t.startswith('NOIT') or t.startswith('NOCT') or t.startswith('NOTUR'):
        return 'NOITE'
    return 'MANHA'


def _minutos(h):
    return h.hour * 60 + h.minute


def _hora(minutos):
    return dt.time((minutos // 60) % 24, minutos % 60)


def configuracao(escola, ano, turno):
    turno = normalizar_turno(turno)
    c = ConfiguracaoHorario.objects.filter(escola=escola, ano_letivo=ano, turno=turno).first()
    if c:
        return {'turno': turno, 'dias': c.dias or [1, 2, 3, 4, 5], 'hora_inicio': c.hora_inicio.strftime('%H:%M'),
                'duracao_minutos': c.duracao_minutos, 'tempos_por_dia': c.tempos_por_dia,
                'intervalos': list(c.intervalos or []), 'gravada': True}
    return {'turno': turno, 'dias': [1, 2, 3, 4, 5], **PADRAO[turno], 'gravada': False}


def guardar_configuracao(escola, ano, dados):
    turno = str(dados.get('turno') or '').upper()
    if turno not in TURNOS:
        raise ValidationError({'turno': 'Escolha o turno: Manhã, Tarde ou Noite.'})
    try:
        dias = sorted({int(d) for d in dados.get('dias') or []})
        h = dt.datetime.strptime(str(dados.get('hora_inicio'))[:5], '%H:%M').time()
        duracao = int(dados.get('duracao_minutos'))
        tempos = int(dados.get('tempos_por_dia'))
        intervalos = [int(x) for x in (dados.get('intervalos') or [])]
    except (TypeError, ValueError):
        raise ValidationError({'configuracao': 'Preencha dias, hora de entrada, duração e número de tempos.'})
    if not dias or any(d not in DIAS for d in dias):
        raise ValidationError({'dias': 'Escolha pelo menos um dia, de segunda a sábado.'})
    if not 20 <= duracao <= 120:
        raise ValidationError({'duracao_minutos': 'A duração de cada aula vai de 20 a 120 minutos.'})
    if not 1 <= tempos <= 12:
        raise ValidationError({'tempos_por_dia': 'Indique de 1 a 12 tempos por dia.'})
    if any(not 0 <= x <= 90 for x in intervalos):
        raise ValidationError({'intervalos': 'Cada intervalo vai de 0 a 90 minutos.'})
    if _minutos(h) + tempos * duracao + sum(intervalos[:tempos - 1]) > 24 * 60:
        raise ValidationError({'tempos_por_dia': 'O turno passa da meia-noite.'})
    ConfiguracaoHorario.objects.update_or_create(
        escola=escola, ano_letivo=ano, turno=turno,
        defaults={'dias': dias, 'hora_inicio': h, 'duracao_minutos': duracao, 'tempos_por_dia': tempos,
                  'intervalos': intervalos[:max(0, tempos - 1)]})
    return configuracao(escola, ano, turno)


def horas_dos_tempos(cfg):
    """[(tempo, inicio_min, fim_min)]."""
    h, m = (int(x) for x in cfg['hora_inicio'].split(':'))
    inicio, saida = h * 60 + m, []
    for t in range(1, cfg['tempos_por_dia'] + 1):
        saida.append((t, inicio, inicio + cfg['duracao_minutos']))
        pausa = cfg['intervalos'][t - 1] if t - 1 < len(cfg['intervalos']) else 0
        inicio += cfg['duracao_minutos'] + pausa
    return saida


def slots_de(cfg):
    return [motor.Slot(d, t, i, f) for d in cfg['dias'] for t, i, f in horas_dos_tempos(cfg)]


def turmas_no_ambito(escola, ano, turno=None, classe=None, turma_id=None):
    qs = Turma.objects.filter(escola=escola, ano_letivo=ano)
    if turma_id:
        qs = qs.filter(id=turma_id)
    if classe:
        qs = qs.filter(grau_ano=classe)
    lista = list(qs.order_by('grau_ano', 'nome'))
    if turno:
        lista = [t for t in lista if normalizar_turno(t.turno) == normalizar_turno(turno)]
    return lista


def carga_da_turma(escola, turma, alocacoes):
    """[(disciplina, professor|None, tempos_semanais)] a partir do Plano Curricular e da atribuição de disciplinas."""
    discs = _disciplinas_da_turma(escola, turma)
    do_ano = [d for d in discs if d.ano_letivo == turma.ano_letivo]
    discs = do_ano or discs
    por_nome = {d.nome.strip().lower(): d for d in discs}
    professor = {}
    for al in alocacoes:  # a atribuição real manda (também inclui disciplinas fora do plano)
        chave = al.disciplina.nome.strip().lower()
        por_nome[chave] = al.disciplina
        professor.setdefault(chave, al.professor)
    return [(d, professor.get(k), d.carga_horaria or 0) for k, d in sorted(por_nome.items())]


def _alocacoes_por_turma(escola, turmas):
    mapa = defaultdict(list)
    for al in (AlocacaoDocente.objects.filter(escola=escola, turma__in=turmas, professor__ativo=True)
               .select_related('professor', 'disciplina').order_by('created_at')):
        mapa[al.turma_id].append(al)
    return mapa


def _nome_turma(t):
    return f'{t.grau_ano} · {t.nome}'


def verificar(escola, ano, turmas):
    """Problemas antes de gerar. `bloqueia` = a aula não pode ser colocada (ou não cabe)."""
    alocacoes = _alocacoes_por_turma(escola, turmas)
    problemas, carga_prof, profs = [], defaultdict(int), {}
    if not turmas:
        problemas.append({'bloqueia': True, 'texto': 'Não há turmas neste âmbito. Cadastre as turmas primeiro.'})
    total = 0
    for t in turmas:
        cfg = configuracao(escola, ano, t.turno)
        vagas = len(cfg['dias']) * cfg['tempos_por_dia']
        carga = carga_da_turma(escola, t, alocacoes[t.id])
        if not carga:
            problemas.append({'bloqueia': True, 'texto': f'{_nome_turma(t)}: sem disciplinas no Plano Curricular.'})
        soma = 0
        for d, p, n in carga:
            if not 1 <= n <= MAX_TEMPOS_SEMANA_DISCIPLINA:
                problemas.append({'bloqueia': True, 'texto': f'{_nome_turma(t)} · {d.nome}: carga semanal «{n}» inválida (indique os tempos por semana no Plano Curricular).'})
                continue
            soma += n
            if p is None:
                problemas.append({'bloqueia': False, 'texto': f'{_nome_turma(t)} · {d.nome}: sem professor atribuído ({n} tempos entram no horário sem docente).'})
            else:
                carga_prof[p.id] += n
                profs[p.id] = p
        total += soma
        if soma > vagas:
            problemas.append({'bloqueia': True, 'texto': f'{_nome_turma(t)}: {soma} tempos por semana e só {vagas} vagas no turno da {TURNOS[cfg["turno"]]}. Aumente os tempos por dia ou os dias.'})
    for pid, n in carga_prof.items():
        p = profs[pid]
        if n > (p.carga_horaria_semanal or 0):
            problemas.append({'bloqueia': False, 'texto': f'{p.nome} {p.apelido or ""}: {n} tempos atribuídos, acima da carga semanal de {p.carga_horaria_semanal} (horas extras).'})
    return {'turmas': len(turmas), 'tempos': total, 'problemas': problemas}


def regras_blocos(escola, ano):
    """{(classe, disciplina): distribuição} gravadas pela escola."""
    return {(r.classe, r.disciplina): r.distribuicao
            for r in RegraBlocosHorario.objects.filter(escola=escola, ano_letivo=ano)}


def distribuicao_de(regras, classe, disciplina):
    """A regra mais específica ganha; sem regra, duplas."""
    nome = disciplina.strip().lower()
    for chave in ((classe, nome), ('', nome), (classe, ''), ('', '')):
        if chave in regras:
            return regras[chave]
    return RegraBlocosHorario.DUPLA


def blocos_de(tempos, distribuicao):
    """3 → [2, 1]; 4 → [2, 2]; 5 → [2, 2, 1]."""
    if distribuicao == RegraBlocosHorario.SIMPLES:
        return [1] * tempos
    return [2] * (tempos // 2) + [1] * (tempos % 2)


def guardar_regra_blocos(escola, ano, dados):
    classe = str(dados.get('classe') or '').strip()[:60]
    disciplina = str(dados.get('disciplina') or '').strip().lower()[:150]
    distribuicao = str(dados.get('distribuicao') or '').strip().upper()
    filtro = {'escola': escola, 'ano_letivo': ano, 'classe': classe, 'disciplina': disciplina}
    if not distribuicao:  # volta ao que se aplica por omissão
        RegraBlocosHorario.objects.filter(**filtro).delete()
    elif distribuicao in (RegraBlocosHorario.DUPLA, RegraBlocosHorario.SIMPLES):
        RegraBlocosHorario.objects.update_or_create(**filtro, defaults={'distribuicao': distribuicao})
    else:
        raise ValidationError({'distribuicao': 'Escolha duplas ou aulas simples.'})


def _unidades(linhas, tamanhos):
    """Reparte as aulas existentes de uma disciplina pelos blocos: [(tamanho, [linhas do bloco])]."""
    linhas = sorted(linhas, key=lambda h: (h.dia_semana, h.tempo))
    pares, soltas, i = [], [], 0
    while i < len(linhas):
        a = linhas[i]
        b = linhas[i + 1] if i + 1 < len(linhas) else None
        if 2 in tamanhos and b and (b.dia_semana, b.tempo) == (a.dia_semana, a.tempo + 1):
            pares.append([a, b])
            i += 2
        else:
            soltas.append([a])
            i += 1
    pares.sort(key=lambda g: not any(h.fixo for h in g))
    duplas = tamanhos.count(2)
    sobra = [[h] for g in pares[duplas:] for h in g]
    pares = pares[:duplas]
    soltas = sorted(soltas + sobra, key=lambda g: not g[0].fixo)
    tamanhos = list(tamanhos)
    # uma aula fixada à mão manda: se não há lugar simples para ela, parte-se uma dupla
    while sum(g[0].fixo for g in soltas) > tamanhos.count(1) and tamanhos.count(2) > len(pares):
        tamanhos.remove(2)
        tamanhos += [1, 1]
    return [(n, (pares if n == 2 else soltas).pop(0) if (pares if n == 2 else soltas) else []) for n in tamanhos]


def carga_dos_professores(escola, turmas, linhas):
    """Carga de todos os professores: [{professor, linhas:[(disciplina, classe, turma, previstos, no_horario)]}].

    `previstos` vem do Plano Curricular e da atribuição; `no_horario` conta as aulas da versão consultada.
    """
    alocacoes = _alocacoes_por_turma(escola, turmas)
    ids = {t.id for t in turmas}
    contas = {}  # (professor_id, turma_id, disciplina_id) -> [previstos, no_horario, nome da disciplina]
    for t in turmas:
        for d, p, n in carga_da_turma(escola, t, alocacoes[t.id]):
            contas[(p.id if p else None, t.id, d.id)] = [n, 0, d.nome]
    for h in linhas:
        if h.turma_id in ids:
            contas.setdefault((h.professor_id, h.turma_id, h.disciplina_id), [0, 0, h.disciplina.nome])[1] += 1
    turma_de = {t.id: t for t in turmas}
    por_prof = defaultdict(list)
    for (pid, tid, _), (previstos, colocados, disciplina) in contas.items():
        t = turma_de[tid]
        por_prof[pid].append((disciplina, t.grau_ano, t.nome, previstos, colocados))
    ordem = lambda x: (x[1], x[2], x[0])
    saida = []
    for p in Professor.objects.filter(escola=escola).order_by('nome', 'apelido'):
        if p.id in por_prof or p.ativo:
            saida.append({'professor': f'{p.nome} {p.apelido or ""}'.strip(), 'linhas': sorted(por_prof.get(p.id, []), key=ordem)})
    if None in por_prof:
        saida.append({'professor': 'Sem professor atribuído', 'linhas': sorted(por_prof[None], key=ordem)})
    return saida


def _trabalho(escola, turmas_ids):
    """Versão de trabalho de cada turma: o rascunho, se existir; senão a vigente."""
    linhas = defaultdict(lambda: {APROVADO: [], RASCUNHO: []})
    for h in HorarioEscolar.objects.filter(escola=escola, turma_id__in=turmas_ids).select_related('turma'):
        linhas[h.turma_id][h.status_aprovacao].append(h)
    return {tid: v[RASCUNHO] or v[APROVADO] for tid, v in linhas.items()}


def garantir_rascunho(escola, turma, user=None):
    """Antes de mexer numa turma sem rascunho, copia o horário vigente para rascunho."""
    qs = HorarioEscolar.objects.filter(escola=escola, turma=turma)
    if qs.filter(status_aprovacao=RASCUNHO).exists():
        return
    HorarioEscolar.objects.bulk_create([
        HorarioEscolar(escola=escola, turma=turma, disciplina_id=h.disciplina_id, professor_id=h.professor_id,
                       dia_semana=h.dia_semana, tempo=h.tempo, hora_inicio=h.hora_inicio, hora_fim=h.hora_fim,
                       sala=h.sala, fixo=h.fixo, status_aprovacao=RASCUNHO, elaborado_por=user)
        for h in qs.filter(status_aprovacao=APROVADO)])


def _indisponiveis(escola, ano):
    """{(professor_id, dia, inicio_min)} segundo os tempos de cada turno."""
    horas = {t: horas_dos_tempos(configuracao(escola, ano, t)) for t in TURNOS}
    saida = set()
    for i in IndisponibilidadeProfessor.objects.filter(escola=escola):
        for tempo, inicio, fim in horas.get(i.turno, ()):
            if i.tempo not in (0, tempo):
                continue
            # bloqueia também o tempo de outro turno que se sobreponha
            for outros in horas.values():
                saida.update((i.professor_id, i.dia_semana, o_ini) for _, o_ini, o_fim in outros if o_ini < fim and inicio < o_fim)
    return saida


@transaction.atomic
def gerar(escola, ano, user, turno=None, classe=None, turma_id=None, actualizar=False, segundos=25.0):
    """Gera (de raiz) ou actualiza (mantendo o possível) o rascunho das turmas do âmbito."""
    from apps.tenants.models import Escola
    Escola.objects.select_for_update().filter(pk=escola.pk).first()  # uma geração de cada vez por escola
    turmas = turmas_no_ambito(escola, ano, turno, classe, turma_id)
    if not turmas:
        raise ValidationError({'turmas': 'Não há turmas neste âmbito.'})
    ids = [t.id for t in turmas]
    alocacoes = _alocacoes_por_turma(escola, turmas)
    actuais = _trabalho(escola, ids)

    slots, aulas, disciplinas = {}, [], {}
    regras = regras_blocos(escola, ano)
    for t in turmas:
        cfg = configuracao(escola, ano, t.turno)
        slots[t.id] = slots_de(cfg)
        por_pos = {(s.dia, s.tempo): s for s in slots[t.id]}
        existentes = defaultdict(list)
        for h in sorted(actuais.get(t.id, []), key=lambda x: (not x.fixo, x.dia_semana, x.tempo)):
            if actualizar or h.fixo:
                existentes[h.disciplina_id].append(h)
        for d, p, n in carga_da_turma(escola, t, alocacoes[t.id]):
            if not 1 <= n <= MAX_TEMPOS_SEMANA_DISCIPLINA:
                continue
            disciplinas[d.id] = d
            nome = d.nome.lower()
            tamanhos = blocos_de(n, distribuicao_de(regras, t.grau_ano, d.nome))
            for tamanho, linhas_bloco in _unidades(existentes.get(d.id, []), tamanhos):
                h = linhas_bloco[0] if linhas_bloco else None
                pos = por_pos.get((h.dia_semana, h.tempo)) if h else None
                if pos and tamanho > 1:
                    seguinte = por_pos.get((h.dia_semana, h.tempo + 1))
                    pos = motor.Slot(pos.dia, pos.tempo, pos.inicio, seguinte.fim, 2,
                                     seguinte.inicio - pos.fim) if seguinte else None
                fixa = bool(pos) and any(x.fixo for x in linhas_bloco)
                aulas.append(motor.Aula(
                    turma=t.id, disciplina=d.id, professor=p.id if p else None,
                    sala=(h.sala if h and h.fixo and h.sala else (t.sala or '')).strip(),
                    nucleo=nome.startswith(('matem', 'língua port', 'lingua port', 'portugu')),
                    fisica=nome.startswith(('educação fís', 'educacao fis')),
                    fixa=fixa, anterior=pos, tamanho=tamanho))

    # Turmas fora do âmbito continuam a ocupar professores e salas
    outras = Turma.objects.filter(escola=escola, ano_letivo=ano).exclude(id__in=ids).values_list('id', flat=True)
    externa = [(h.professor_id, (h.sala or '').strip(),
                motor.Slot(h.dia_semana, h.tempo, _minutos(h.hora_inicio), _minutos(h.hora_fim)))
               for linhas in _trabalho(escola, list(outras)).values() for h in linhas]

    por_colocar = motor.gerar(slots, aulas, externa, _indisponiveis(escola, ano), segundos=segundos)

    antes = {(h.turma_id, h.disciplina_id, h.dia_semana, h.tempo) for linhas in actuais.values() for h in linhas}
    HorarioEscolar.objects.filter(escola=escola, turma_id__in=ids, status_aprovacao=RASCUNHO).delete()
    # cada dupla grava os seus dois tempos, com a hora de cada um
    hora_de = {t: {(x.dia, x.tempo): x for x in ss} for t, ss in slots.items()}
    novas = [HorarioEscolar(
        escola=escola, turma_id=a.turma, disciplina_id=a.disciplina, professor_id=a.professor,
        dia_semana=a.slot.dia, tempo=n, hora_inicio=_hora(hora_de[a.turma][(a.slot.dia, n)].inicio),
        hora_fim=_hora(hora_de[a.turma][(a.slot.dia, n)].fim),
        sala=a.sala[:50], fixo=a.fixa, status_aprovacao=RASCUNHO, elaborado_por=user)
        for a in aulas if a.slot is not None for n in motor.tempos_de(a.slot)]
    HorarioEscolar.objects.bulk_create(novas)

    depois = {(h.turma_id, h.disciplina_id, h.dia_semana, h.tempo) for h in novas}
    nomes = {t.id: _nome_turma(t) for t in turmas}
    faltas = defaultdict(int)
    for a in por_colocar:
        faltas[(a.turma, a.disciplina, a.professor)] += a.tamanho
    separadas = sorted({f'{nomes[a.turma]} · {disciplinas[a.disciplina].nome}: não coube em aula dupla; ficou em aulas simples.'
                        for a in aulas if a.separada})
    nomes_prof = {p.id: f'{p.nome} {p.apelido or ""}'.strip() for p in Professor.objects.filter(escola=escola)}
    return {
        'turmas': len(turmas), 'colocadas': len(novas), 'mantidas': len(antes & depois),
        'por_colocar': [{'turma': nomes[t], 'disciplina': disciplinas[d].nome, 'professor': nomes_prof.get(p, ''), 'tempos': n}
                        for (t, d, p), n in faltas.items()],
        'avisos': [{'bloqueia': False, 'texto': x} for x in separadas] + verificar(escola, ano, turmas)['problemas'],
    }


def choques(linhas):
    """Lista de textos dos choques de professor ou sala numa colecção de aulas."""
    por_chave = defaultdict(list)
    for h in linhas:
        if h.professor_id:
            por_chave[('p', h.professor_id, h.dia_semana)].append(h)
        if (h.sala or '').strip():
            por_chave[('s', h.sala.strip(), h.dia_semana)].append(h)
    saida = []
    for (tipo, _, dia), grupo in por_chave.items():
        grupo.sort(key=lambda h: h.hora_inicio)
        for a, b in zip(grupo, grupo[1:]):
            if b.hora_inicio < a.hora_fim and a.turma_id != b.turma_id:
                quem = f'Professor {a.professor.nome}' if tipo == 'p' else f'Sala {a.sala}'
                saida.append(f'{quem}: {DIAS[dia]} {b.hora_inicio:%H:%M}, em {_nome_turma(a.turma)} e {_nome_turma(b.turma)}.')
    return saida


@transaction.atomic
def publicar(escola, turmas_ids, user):
    """O rascunho das turmas passa a horário vigente. Recusa se criar choques. Devolve o nº de tempos."""
    from apps.tenants.models import Escola
    Escola.objects.select_for_update().filter(pk=escola.pk).first()
    rascunho = HorarioEscolar.objects.filter(escola=escola, turma_id__in=turmas_ids, status_aprovacao=RASCUNHO)
    com_rascunho = list(rascunho.values_list('turma_id', flat=True).distinct())
    if not com_rascunho:
        return 0
    anos = Turma.objects.filter(id__in=com_rascunho).values_list('ano_letivo', flat=True)
    base = HorarioEscolar.objects.filter(escola=escola, turma__ano_letivo__in=list(anos)).select_related('turma', 'professor')
    resultado = list(base.filter(status_aprovacao=APROVADO).exclude(turma_id__in=com_rascunho))
    resultado += list(base.filter(status_aprovacao=RASCUNHO, turma_id__in=com_rascunho))
    conflitos = choques(resultado)
    if conflitos:
        raise ValidationError({'choques': conflitos[:10]})

    # Só avisa quem teve mudanças: compara o vigente com o que vai passar a vigente, turma a turma.
    def _aulas(status, turma):
        return {(h.disciplina_id, h.professor_id, h.dia_semana, h.tempo, h.hora_inicio, h.hora_fim, h.sala)
                for h in base if h.turma_id == turma and h.status_aprovacao == status}
    base = list(base.filter(turma_id__in=com_rascunho))
    mudaram, professores, anos_mudados = [], set(), {}
    for tid in com_rascunho:
        antes, depois = _aulas(APROVADO, tid), _aulas(RASCUNHO, tid)
        if antes != depois:
            mudaram.append(tid)
            professores.update(x[1] for x in antes ^ depois if x[1])
            anos_mudados.setdefault(next(h.turma.ano_letivo for h in base if h.turma_id == tid), []).append(tid)

    HorarioEscolar.objects.filter(escola=escola, turma_id__in=com_rascunho, status_aprovacao=APROVADO).delete()
    total = rascunho.update(status_aprovacao=APROVADO, aprovado_por=user)
    for ano, turmas_ano in anos_mudados.items():
        avisos.registar(escola, ano, turmas_ano, professores, user)
    return total


def descartar(escola, turmas_ids):
    return HorarioEscolar.objects.filter(escola=escola, turma_id__in=turmas_ids, status_aprovacao=RASCUNHO).delete()[0]


@transaction.atomic
def mover(escola, aula, dia, tempo, user):
    """Ajuste manual no rascunho: move a aula (ou troca com a que lá está), recusando choques."""
    turma = aula.turma
    cfg = configuracao(escola, turma.ano_letivo, turma.turno)
    horas = {t: (i, f) for t, i, f in horas_dos_tempos(cfg)}
    if dia not in cfg['dias'] or tempo not in horas:
        raise ValidationError({'destino': 'Esse dia ou tempo não existe no turno da turma.'})
    garantir_rascunho(escola, turma, user)
    base = HorarioEscolar.objects.filter(escola=escola, turma=turma, status_aprovacao=RASCUNHO)
    origem = base.filter(dia_semana=aula.dia_semana, tempo=aula.tempo).first()
    if origem is None:
        raise ValidationError({'aula': 'A aula já não existe no rascunho.'})
    if (origem.dia_semana, origem.tempo) == (dia, tempo):
        return
    destino = base.filter(dia_semana=dia, tempo=tempo).first()
    trocas = [(origem, dia, tempo)]
    if destino:
        trocas.append((destino, origem.dia_semana, origem.tempo))
    novas = []
    for h, d, t in trocas:
        h.dia_semana, h.tempo = d, t
        h.hora_inicio, h.hora_fim = _hora(horas[t][0]), _hora(horas[t][1])
        novas.append(h)
    indisponivel = _indisponiveis(escola, turma.ano_letivo)
    for h in novas:
        if h.professor_id and (h.professor_id, h.dia_semana, _minutos(h.hora_inicio)) in indisponivel:
            raise ValidationError({'destino': 'O professor não está disponível nesse tempo.'})
    outras = Turma.objects.filter(escola=escola, ano_letivo=turma.ano_letivo).exclude(id=turma.id).values_list('id', flat=True)
    externas = [x for linhas in _trabalho(escola, list(outras)).values() for x in linhas]
    ids_novas = {h.id for h in novas}
    for x in externas:
        for h in novas:
            if x.dia_semana == h.dia_semana and x.hora_inicio < h.hora_fim and h.hora_inicio < x.hora_fim:
                if h.professor_id and x.professor_id == h.professor_id:
                    raise ValidationError({'destino': f'Choque: o professor já tem aula em {_nome_turma(x.turma)} nessa hora.'})
                if h.sala and x.sala == h.sala:
                    raise ValidationError({'destino': f'Choque: a sala {h.sala} está ocupada por {_nome_turma(x.turma)}.'})
    valores = [(h.id, h.dia_semana, h.tempo, h.hora_inicio, h.hora_fim) for h in novas]
    base.filter(id__in=ids_novas).delete()  # apaga e recria para não violar a unicidade a meio da troca
    for h in novas:
        h._state.adding = True
    HorarioEscolar.objects.bulk_create(novas)
    return valores


def grelha(linhas, cfgs):
    """Grelha(s) por turno: {turno, dias, tempos:[{tempo, inicio, fim, celulas:{dia:[aulas]}}]}."""
    por_turno = defaultdict(list)
    for h in linhas:
        por_turno[normalizar_turno(h.turma.turno)].append(h)
    saida = []
    for turno in TURNOS:
        if turno not in cfgs:
            continue
        cfg, aulas = cfgs[turno], por_turno.get(turno, [])
        dias = sorted(set(cfg['dias']) | {h.dia_semana for h in aulas})
        horas = {t: (_hora(i).strftime('%H:%M'), _hora(f).strftime('%H:%M')) for t, i, f in horas_dos_tempos(cfg)}
        for h in aulas:  # tempos antigos fora da configuração continuam visíveis
            horas.setdefault(h.tempo, (h.hora_inicio.strftime('%H:%M'), h.hora_fim.strftime('%H:%M')))
        tempos = []
        for t in sorted(horas):
            celulas = {}
            for d in dias:
                celulas[d] = [{
                    'id': str(h.id), 'disciplina': h.disciplina.nome,
                    'professor': f'{h.professor.nome} {h.professor.apelido or ""}'.strip() if h.professor else '',
                    'turma': _nome_turma(h.turma), 'sala': h.sala, 'fixo': h.fixo,
                } for h in aulas if h.dia_semana == d and h.tempo == t]
            tempos.append({'tempo': t, 'inicio': horas[t][0], 'fim': horas[t][1], 'celulas': celulas})
        saida.append({'turno': turno, 'turno_nome': TURNOS[turno], 'dias': [{'n': d, 'nome': DIAS[d]} for d in dias],
                      'tempos': tempos, 'aulas': len(aulas)})
    return saida
