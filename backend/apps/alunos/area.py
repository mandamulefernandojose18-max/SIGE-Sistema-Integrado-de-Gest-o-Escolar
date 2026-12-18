"""Secção / Área do aluno: fonte única. O sistema nunca adivinha.

A área só se preenche sozinha quando há uma única resposta (a turma tem área específica, ou a classe tem uma só
área). Nos outros casos fica por definir ('') e o aluno frequenta apenas as disciplinas comuns a todas as áreas.
"""
from apps.disciplinas import plano

GERAIS = plano.SEM_AREA | {'null'}     # só valores vazios ou genéricos: o resto é dado do aluno e nunca se substitui
GERAL = 'Ensino Geral'


def especifica(area):
    return ' '.join(str(area or '').split()).lower() not in GERAIS


def _memo(cache, chave, calcular):
    if cache is None:
        return calcular()
    if chave not in cache:
        cache[chave] = calcular()
    return cache[chave]


def areas_possiveis(escola, classe, cache=None):
    """Áreas da classe: as do Plano Curricular; sem plano, as registadas nas disciplinas da classe."""
    if not escola or not classe:
        return []

    def calcular():
        nomes = [a.nome for a in plano.areas_da_classe(escola, classe)]
        if nomes or plano.classes_configuradas(escola):
            return nomes
        return sorted({d.area for d in plano.disciplinas_da_classe(escola, classe) if especifica(d.area)})

    return _memo(cache, ('areas', escola.pk, plano.chave_classe(classe)), calcular)


def faz_todas_as_areas(escola, classe):
    """Classe de exame do 1.º Ciclo (7.ª–9.ª): o aluno faz todas as áreas (CCS, MCN e AP); não há uma a escolher."""
    tipo, numero = plano.chave_classe(classe)
    return bool(escola) and tipo == 'C' and numero in ('7', '8', '9') and plano.classe_tem_exame(escola, classe)


def exige_area(escola, classe, cache=None):
    """A classe tem Secções / Áreas. Sem Plano Curricular, a 11ª e a 12ª têm sempre."""
    if not escola or not classe or faz_todas_as_areas(escola, classe):
        return False
    if areas_possiveis(escola, classe, cache):
        return True
    return not plano.classes_configuradas(escola) and plano.chave_classe(classe) in (('C', '11'), ('C', '12'))


def area_certa(escola, classe, area, turma=None, cache=None):
    """A área que se pode afirmar: a do aluno; a da turma; a única da classe. Senão '' (por definir)."""
    if especifica(area):
        return str(area).strip()
    if turma is not None and especifica(getattr(turma, 'area', None)):
        return turma.area
    possiveis = areas_possiveis(escola, classe, cache)
    if len(possiveis) == 1:
        return possiveis[0]
    return '' if exige_area(escola, classe, cache) else GERAL


def por_definir(aluno, cache=None):
    """A escola e a turma são iguais para muitos alunos: o cache evita repetir as consultas em listas e pautas."""
    if especifica(aluno.area):
        return False
    escola = _memo(cache, ('escola', aluno.escola_id), lambda: aluno.escola)
    turma = _memo(cache, ('turma', aluno.turma_id), lambda: aluno.turma) if aluno.turma_id else None
    return not area_certa(escola, aluno.classe, aluno.area, turma, cache)


def disciplina_comum(disciplina, areas):
    """Disciplina de todas as áreas da classe (pelos vínculos do plano; sem vínculos, pela área da disciplina)."""
    ligadas = [a for a in areas if any(v.disciplina_id == disciplina.id for v in a.vinculos.all())]
    if ligadas:
        return len(ligadas) == len(areas)
    return not especifica(disciplina.area)


def frequenta_pela_area(aluno, disciplina):
    """Sem área definida, o aluno só entra nas disciplinas comuns, ou naquelas em que já tem notas."""
    if especifica(aluno.area):
        return True
    # A mesma disciplina percorre a turma inteira: guarda nela o que não muda de aluno para aluno
    cache = disciplina.__dict__.setdefault('_areas_memo', {})
    if not por_definir(aluno, cache):
        return True
    escola = _memo(cache, ('escola', aluno.escola_id), lambda: aluno.escola)
    if _memo(cache, ('comum', plano.chave_classe(aluno.classe)),
             lambda: disciplina_comum(disciplina, plano.areas_da_classe(escola, aluno.classe))):
        return True
    from apps.notas.models import Nota, NotaExame
    return (Nota.objects.filter(aluno=aluno, disciplina=disciplina).exists()
            or NotaExame.objects.filter(aluno=aluno, disciplina=disciplina).exists())
