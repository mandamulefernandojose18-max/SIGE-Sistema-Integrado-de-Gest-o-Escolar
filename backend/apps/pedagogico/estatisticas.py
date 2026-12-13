"""Estatísticas de aproveitamento pedagógico por professor/disciplina e por classe (dados reais das notas).

- Professor: por cada disciplina que lecciona, por trimestre (média trimestral MT), por turma.
- Delegado de Disciplina: o mesmo, para todos os professores que leccionam a disciplina na escola.
- Director de Classe: mapa da classe construído a partir do aproveitamento de cada turma (mapa do Director de Turma).
Positiva = nota >= 9,5. Só conta o aluno com média trimestral válida (1.ª e 2.ª ACS e AT lançadas), como na caderneta.
"""
from collections import defaultdict

from apps.alunos.models import Aluno
from apps.notas.models import Nota
from apps.professores.models import AlocacaoDocente
from apps.turmas.models import Turma

PERIODOS = {1: '1_TRIMESTRE', 2: '2_TRIMESTRE', 3: '3_TRIMESTRE'}
NOTA_POSITIVA = 9.5


def _valida(v):
    try:
        return v is not None and 0.0 <= float(v) <= 20.0
    except (TypeError, ValueError):
        return False


def _vazio():
    return {'efectivo': {'h': 0, 'm': 0, 'total': 0}, 'avaliados': {'h': 0, 'm': 0, 'total': 0},
            'positivas': {'h': 0, 'm': 0, 'total': 0, 'pct': 0}, 'negativas': {'h': 0, 'm': 0, 'total': 0, 'pct': 0},
            'media': None}


def _fechar(acc):
    """Transforma contagens em percentagens e média. `acc` traz listas `h`/`m` de notas e o efectivo."""
    out = _vazio()
    out['efectivo'] = acc['efectivo']
    nh, nm = acc['h'], acc['m']
    av_h, av_m = len(nh), len(nm)
    pos_h = sum(1 for n in nh if n >= NOTA_POSITIVA)
    pos_m = sum(1 for n in nm if n >= NOTA_POSITIVA)
    av, pos = av_h + av_m, pos_h + pos_m
    out['avaliados'] = {'h': av_h, 'm': av_m, 'total': av}
    out['positivas'] = {'h': pos_h, 'm': pos_m, 'total': pos, 'pct': round(pos * 100 / av, 1) if av else 0}
    out['negativas'] = {'h': av_h - pos_h, 'm': av_m - pos_m, 'total': av - pos,
                        'pct': round((av - pos) * 100 / av, 1) if av else 0}
    todas = nh + nm
    out['media'] = round(sum(todas) / len(todas), 1) if todas else None
    return out


def _acumulador(efectivo):
    return {'h': [], 'm': [], 'efectivo': efectivo}


def _efectivo(turma_id, cache):
    if turma_id not in cache:
        generos = {str(a.id): (a.genero or 'M').upper() for a in Aluno.objects.filter(turma_id=turma_id, status='ATIVO')}
        h = sum(1 for g in generos.values() if not g.startswith('F'))
        m = len(generos) - h
        cache[turma_id] = ({'h': h, 'm': m, 'total': h + m}, generos)
    return cache[turma_id]


def notas_por_trimestre(alocacoes):
    """{alocacao_id: {1|2|3: acumulador}} lido em lote (uma consulta de notas por turma/disciplina)."""
    cache, resultado = {}, {}
    pares = {(a.turma_id, a.disciplina_id) for a in alocacoes}
    notas = defaultdict(list)
    if pares:
        for n in Nota.objects.filter(turma_id__in={p[0] for p in pares}, disciplina_id__in={p[1] for p in pares}):
            notas[(n.turma_id, n.disciplina_id, n.periodo)].append(n)
    for a in alocacoes:
        efectivo, generos = _efectivo(a.turma_id, cache)
        por_trim = {}
        for t, per in PERIODOS.items():
            acc = _acumulador(efectivo)
            for n in notas.get((a.turma_id, a.disciplina_id, per), []):
                gen = generos.get(str(n.aluno_id))
                if gen is None:  # aluno que já não está activo nesta turma
                    continue
                if not (_valida(n.teste1) and _valida(n.teste2) and _valida(n.avaliacao_trimestral) and _valida(n.media_final)):
                    continue
                if float(n.media_final) <= 0:  # sem notas lançadas (como na caderneta)
                    continue
                (acc['m'] if gen.startswith('F') else acc['h']).append(float(n.media_final))
            por_trim[t] = acc
        resultado[a.id] = por_trim
    return resultado


def _nome(p):
    return f'{p.nome} {p.apelido or ""}'.strip()


def _linhas_alocacoes(alocacoes):
    notas = notas_por_trimestre(alocacoes)
    linhas = []
    for a in alocacoes:
        linhas.append({
            'alocacao_id': str(a.id), 'professor_id': str(a.professor_id), 'professor': _nome(a.professor),
            'disciplina': a.disciplina.nome, 'classe': a.turma.grau_ano, 'turma': a.turma.nome,
            'area': a.turma.area or '',
            'trimestres': {str(t): _fechar(notas[a.id][t]) for t in PERIODOS},
        })
    linhas.sort(key=lambda x: (x['disciplina'].lower(), x['professor'].lower(), x['classe'], x['turma']))
    return linhas


def _alocacoes(escola, ano, **filtros):
    return list(AlocacaoDocente.objects.filter(escola=escola, turma__ano_letivo=ano, **filtros)
                .select_related('professor', 'disciplina', 'turma'))


def estatistica_do_professor(escola, professor, ano):
    """Por disciplina que o professor lecciona: uma linha por turma, com os 3 trimestres (preenche o mapa do Delegado)."""
    linhas = _linhas_alocacoes(_alocacoes(escola, ano, professor=professor))
    agrupado = defaultdict(list)
    for ln in linhas:
        agrupado[ln['disciplina']].append(ln)
    return [{'disciplina': d, 'linhas': ls} for d, ls in sorted(agrupado.items(), key=lambda kv: kv[0].lower())]


def estatistica_do_delegado(escola, disciplina_nome, ano):
    """Todos os professores que leccionam a disciplina (pelo nome) — um bloco por professor, linhas por classe/turma."""
    alocs = _alocacoes(escola, ano, disciplina__nome__iexact=disciplina_nome)
    linhas = _linhas_alocacoes(alocs)
    por_prof = defaultdict(list)
    for ln in linhas:
        por_prof[(ln['professor_id'], ln['professor'])].append(ln)
    return [{'professor_id': pid, 'professor': nome, 'linhas': ls} for (pid, nome), ls in
            sorted(por_prof.items(), key=lambda kv: kv[0][1].lower())]


def estatistica_da_classe(escola, classe, ano, periodo='ANUAL'):
    """Mapa do Director de Classe: uma linha por turma da classe (vinda do aproveitamento de cada Director de Turma)."""
    from apps.pautas.views import compilar_estatisticas_gerais_escola
    dados = compilar_estatisticas_gerais_escola(escola, ano_letivo=ano, periodo=periodo)
    turmas = [t for t in dados['porTurma'] if (t['grau_ano'] or '').strip() == classe.strip()]
    tot = {'turmas': len(turmas)}
    for chave in ('inscritos', 'avaliados', 'aprovados', 'reprovados'):
        tot[chave] = {'h': sum(t[chave]['h'] for t in turmas), 'm': sum(t[chave]['m'] for t in turmas)}
        tot[chave]['total'] = tot[chave]['h'] + tot[chave]['m']
    av = tot['avaliados']['total']
    tot['aprovados']['pct'] = round(tot['aprovados']['total'] * 100 / av, 1) if av else 0
    tot['reprovados']['pct'] = round(tot['reprovados']['total'] * 100 / av, 1) if av else 0
    return {'classe': classe, 'anoLetivo': ano, 'periodo': dados['periodo'], 'turmas': turmas, 'total': tot}


def turmas_da_classe(escola, classe, ano):
    return Turma.objects.filter(escola=escola, grau_ano=classe, ano_letivo=ano)
