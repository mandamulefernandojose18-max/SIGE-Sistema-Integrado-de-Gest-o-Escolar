"""Inscrição por disciplina: o aluno não repetente frequenta todas as disciplinas da Classe/Área; o repetente só as
que escolheu (por omissão, as que reprovou em anos já terminados). Fonte única usada por cadernetas, pautas e exames.
"""
import unicodedata
from types import SimpleNamespace

from django.db.models import Q

from apps.disciplinas import plano

from .area import GERAIS, disciplina_comum, faz_todas_as_areas, frequenta_pela_area


def _normalizar(texto):
    s = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode('ascii')
    return ' '.join(s.lower().split())


def chave_materia(nome, codigo=''):
    """«Inglês» e «Língua Inglesa» são a mesma matéria (a pauta usa o nome oficial expandido)."""
    from apps.pautas.services import identificar_materia_canonica
    return identificar_materia_canonica(SimpleNamespace(nome=nome or '', codigo=codigo or '')) or _normalizar(nome)


def repetencia_em_vigor(aluno):
    """A escolha de disciplinas só vale para a classe em que foi feita (ao mudar de classe deixa de valer)."""
    return bool(aluno.repetente and aluno.disciplinas_inscritas
                and plano.mesma_classe(aluno.classe, aluno.repetencia_classe))


def e_repetente(aluno):
    return repetencia_em_vigor(aluno) or bool(aluno.repetente and not aluno.disciplinas_inscritas)


def cursa(aluno, disciplina):
    if not repetencia_em_vigor(aluno):
        return frequenta_pela_area(aluno, disciplina)
    ids, chaves = set(), set()
    for d in aluno.disciplinas_inscritas:
        ids.add(str(d.get('id')))
        chaves.add(chave_materia(d.get('nome'), d.get('codigo')))
    return str(disciplina.id) in ids or chave_materia(disciplina.nome, disciplina.codigo) in chaves


def ids_que_nao_cursam(alunos_qs, disciplina):
    # Só podem ficar de fora os repetentes e os alunos sem área específica
    candidatos = Q(repetente=True) | Q(area__isnull=True)
    for geral in GERAIS:
        candidatos |= Q(area__iexact=geral)
    return [a.id for a in alunos_qs.filter(candidatos) if not cursa(a, disciplina)]


def disciplinas_de_matricula(aluno, escola):
    """Disciplinas que constam na matrícula: as do plano da classe/área; o repetente, só as que vai frequentar."""
    from common.utils.avaliacoes_mocambique import obter_disciplinas_plano_curricular
    todas = obter_disciplinas_plano_curricular(aluno, escola)
    if not repetencia_em_vigor(aluno):
        return todas
    do_plano = {chave_materia(d.get('nome'), d.get('codigo')): d for d in todas}
    saida = []
    for numero, escolhida in enumerate(aluno.disciplinas_inscritas, 1):
        base = do_plano.get(chave_materia(escolhida.get('nome'), escolhida.get('codigo')), {})
        saida.append({**base, 'numero': numero, 'nome': escolhida.get('nome', ''),
                      'codigo': base.get('codigo') or escolhida.get('codigo', '')})
    return saida


def disciplinas_do_plano(escola, classe, area=None):
    """Disciplinas da Classe (e da Área/Secção, quando a classe as tem), sem repetir matérias."""
    todas = plano.disciplinas_da_classe(escola, classe)
    areas = [] if faz_todas_as_areas(escola, classe) else plano.areas_da_classe(escola, classe)
    nome_area = _normalizar(area)
    if areas and nome_area in plano.SEM_AREA:
        # Área por definir: só as disciplinas comuns a todas as áreas
        todas = [d for d in todas if disciplina_comum(d, areas)]
    elif areas and nome_area:
        da_area = [a for a in areas if _normalizar(a.nome) == nome_area]
        if da_area:
            ligadas = {v.disciplina_id for a in da_area for v in a.vinculos.all()}
            escolhidas = [d for d in todas if d.id in ligadas]
        else:
            escolhidas = []
        if not escolhidas:
            escolhidas = [d for d in todas
                          if _normalizar(d.area) == nome_area or _normalizar(d.area) in plano.SEM_AREA]
        todas = escolhidas or todas
    vistas = {}
    for d in todas:
        vistas.setdefault(_normalizar(d.nome), d)
    return sorted(vistas.values(), key=lambda d: _normalizar(d.nome))


def area_do_1_ciclo(nome, codigo=''):
    """'CCS', 'MCN', 'AP' ou None: a mesma regra das pautas de exame."""
    from apps.pautas.services import area_exame_da_disciplina
    return area_exame_da_disciplina(SimpleNamespace(nome=nome or '', codigo=codigo or ''))


def disciplinas_por_area(aluno, escola):
    """Só nas classes de exame do 1.º Ciclo: [(sigla, [nomes])] que o aluno frequenta (CCS, MCN, AP); nas outras, [].

    O não repetente faz todas as da classe (as registadas na escola; sem registo, as do plano nacional)."""
    turma = getattr(aluno, 'turma', None)
    classe = aluno.classe or getattr(turma, 'grau_ano', '')
    if not faz_todas_as_areas(escola, classe):
        return []
    if repetencia_em_vigor(aluno):
        lista = [(d.get('nome', ''), d.get('codigo', '')) for d in aluno.disciplinas_inscritas]
    else:
        lista = [(d.nome, d.codigo) for d in disciplinas_do_plano(escola, classe)] or \
                [(d.get('nome', ''), d.get('codigo', '')) for d in disciplinas_de_matricula(aluno, escola)]
    grupos = {}
    for nome, codigo in lista:
        grupos.setdefault(area_do_1_ciclo(nome, codigo) or 'Outras', []).append(nome)
    return [(sigla, grupos[sigla]) for sigla in ('CCS', 'MCN', 'AP', 'Outras') if sigla in grupos]


def nomes_das_areas(grupos):
    return ', '.join(sigla for sigla, _ in grupos if sigla != 'Outras')


def _valida(nota):
    campos = ('teste1', 'teste2', 'teste3', 'teste4', 'trabalho', 'avaliacao_trimestral', 'media_final')
    return bool(nota.anotacao) or any((getattr(nota, c, None) or 0) > 0 for c in campos)


def resultados_anteriores(aluno, classe):
    """{matéria: {'ano', 'media', 'reprovou', 'nome'}} das frequências da mesma classe em anos já terminados.

    Para cada disciplina conta o ano mais recente com notas; havendo exame, pesa frequência e exame como na pauta."""
    from apps.notas.models import Nota, NotaExame
    from apps.pedagogico.parametros import limiares_aprovacao

    escola = aluno.escola
    ano_activo = str(getattr(escola, 'ano_letivo_ativo', '') or '')
    notas, exames = {}, {}

    def anterior(turma):
        ano = str(turma.ano_letivo or '')
        return ano if plano.mesma_classe(turma.grau_ano, classe) and ano and (not ano_activo or ano < ano_activo) else ''

    for n in Nota.objects.filter(escola=escola, aluno=aluno).select_related('disciplina', 'turma'):
        ano = anterior(n.turma)
        if ano and _valida(n):
            chave = chave_materia(n.disciplina.nome, n.disciplina.codigo)
            notas.setdefault((chave, ano), []).append((n.media_final or 0, n.disciplina.nome))
    for e in NotaExame.objects.filter(escola=escola, aluno=aluno).select_related('disciplina', 'turma'):
        ano = anterior(e.turma)
        nota = e.exame_2epoca if e.exame_2epoca is not None else e.exame_1epoca
        if ano and nota is not None:
            exames[(chave_materia(e.disciplina.nome, e.disciplina.codigo), ano)] = float(nota)

    cfg = escola.get_config_parametros_exames() if hasattr(escola, 'get_config_parametros_exames') else {}
    peso_f = float(cfg.get('peso_frequencia', 50) or 0)
    peso_e = float(cfg.get('peso_exame', 50) or 0)

    saida = {}
    for (chave, ano), valores in sorted(notas.items(), key=lambda x: x[0][1]):
        media = sum(v for v, _ in valores) / len(valores)
        if (chave, ano) in exames and (peso_f + peso_e):
            media = (media * peso_f + exames[(chave, ano)] * peso_e) / (peso_f + peso_e)
        limite = limiares_aprovacao(escola, classe, ano, 'APROVACAO')['limite_positiva']
        media = int(media + 0.5)
        saida[chave] = {'ano': ano, 'media': media, 'reprovou': media < limite, 'nome': valores[0][1]}
    return saida
