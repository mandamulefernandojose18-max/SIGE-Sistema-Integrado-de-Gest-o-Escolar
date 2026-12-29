"""Ano lectivo de um documento do aluno.

É o ano a que os resultados se referem (o da turma em que concluiu/frequentou), nunca o ano activo da escola:
um documento emitido em 2027 sobre resultados de 2026 diz 2026, e o número do termo é o do Livro desse ano.
"""


def ano_do_aluno(aluno, escola):
    """Ano da turma do aluno; sem turma, o último ano com matrícula ou notas; só depois o ano activo."""
    turma = getattr(aluno, 'turma', None)
    ano = str(getattr(turma, 'ano_letivo', '') or '').strip()
    if ano:
        return ano

    from apps.notas.models import Nota
    from apps.percurso.models import Matricula
    anos = set(Matricula.objects.filter(aluno=aluno, escola=escola).values_list('ano_lectivo', flat=True))
    anos |= set(Nota.objects.filter(aluno=aluno, escola=escola).values_list('turma__ano_letivo', flat=True))
    anos = [str(a) for a in anos if a]
    return max(anos) if anos else str(escola.ano_letivo_ativo or '')


def do_ano_da_turma(aluno, notas):
    """Só as notas do ano da turma do aluno, para um documento não misturar anos (sem turma, ficam todas)."""
    ano = str(getattr(getattr(aluno, 'turma', None), 'ano_letivo', '') or '').strip()
    if not ano:
        return list(notas)
    return [n for n in notas if not n.turma_id or str(n.turma.ano_letivo) == ano]
