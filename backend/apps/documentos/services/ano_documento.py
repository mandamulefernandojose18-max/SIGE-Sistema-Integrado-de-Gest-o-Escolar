"""Ano lectivo dos documentos.

Sem escolha, é o ano da turma do aluno; nunca o ano activo da escola. Quem emite pode pedir outro ano (?anoLetivo=):
o documento sai com a turma, a classe e as notas que o aluno teve nesse ano. O Certificado não usa a escolha:
sai sempre pelo ano de conclusão. Nada disto se grava: a troca de turma é só em memória, para o documento.
"""
import re

from django.db.models import Count


def ano_pedido(request):
    """Ano escolhido no pedido (?anoLetivo=2026); None se não foi escolhido."""
    valor = str(request.query_params.get('anoLetivo') or request.query_params.get('ano') or '').strip()
    return valor if re.fullmatch(r'\d{4}', valor) else None


def _por_no_ano(aluno, ano, turma, classe, area):
    aluno.turma = turma
    aluno.classe = classe
    aluno.area = area or ''
    aluno._ano_documento = ano


def colocar_no_ano(aluno, escola, ano):
    """Põe o aluno (só em memória) na turma que frequentou em `ano`; sem registo desse ano não há documento."""
    from rest_framework.exceptions import NotFound
    from apps.notas.models import Nota, NotaExame
    from apps.percurso.models import Matricula
    from apps.turmas.models import Turma

    if str(getattr(aluno.turma, 'ano_letivo', '') or '') == ano:
        aluno._ano_documento = ano
        return aluno

    matricula = Matricula.objects.filter(aluno=aluno, escola=escola, ano_lectivo=ano, estado='ACTIVA').first()
    turma = matricula.turma if matricula else None
    if not turma or str(turma.ano_letivo) != ano:
        turma = None
        for modelo in (Nota, NotaExame):
            linha = (modelo.objects.filter(aluno=aluno, escola=escola, turma__ano_letivo=ano)
                     .values('turma_id').annotate(n=Count('id')).order_by('-n').first())
            if linha:
                turma = Turma.objects.get(id=linha['turma_id'])
                break
    if not turma and not matricula:
        raise NotFound(f'Não há registo de {aluno.nome} no ano lectivo {ano}: não há documento desse ano para emitir.')

    _por_no_ano(aluno, ano, turma, turma.grau_ano if turma else matricula.classe,
                (turma.area if turma else '') or (matricula.area if matricula else ''))
    return aluno


def alunos_da_turma(turma):
    """Alunos de uma turma, incluindo os que já passaram para um ano seguinte ou concluíram.

    Na turma do ano em curso são os activos nela. Quem entretanto mudou de ano continua na turma antiga
    (reconstituído pela matrícula ou pelas notas), para pautas e lotes de anos anteriores não saírem vazios.
    Mudanças de turma dentro do mesmo ano não contam: o aluno está só na turma actual.
    """
    from apps.alunos.models import Aluno
    from apps.notas.models import Nota, NotaExame
    from apps.percurso.models import Matricula

    atuais = list(Aluno.objects.filter(turma=turma, status='ATIVO').select_related('turma').order_by('nome', 'apelido'))
    ano = str(turma.ano_letivo or '')
    if not ano:
        return atuais

    por_matricula = set(Matricula.objects.filter(turma=turma, estado='ACTIVA').values_list('aluno_id', flat=True))
    por_notas = set(Nota.objects.filter(turma=turma).values_list('aluno_id', flat=True))
    por_notas |= set(NotaExame.objects.filter(turma=turma).values_list('aluno_id', flat=True))
    noutra = set(Matricula.objects.filter(aluno_id__in=por_notas, ano_lectivo=ano, estado='ACTIVA', turma__isnull=False)
                 .exclude(turma=turma).values_list('aluno_id', flat=True))
    candidatos = (por_matricula | (por_notas - noutra)) - {a.id for a in atuais}
    if not candidatos:
        return atuais

    ano_passado = ano < str(turma.escola.ano_letivo_ativo or '')
    antigos = []
    for aluno in Aluno.objects.filter(id__in=candidatos, escola=turma.escola).select_related('turma'):
        ano_actual = str(getattr(aluno.turma, 'ano_letivo', '') or '')
        if ano_actual > ano or (ano_passado and (aluno.turma_id == turma.id or ano_actual != ano)):
            _por_no_ano(aluno, ano, turma, turma.grau_ano, turma.area)
            antigos.append(aluno)
    if not antigos:
        return atuais
    return sorted(atuais + antigos, key=lambda a: ((a.nome or '').lower(), (a.apelido or '').lower()))


def ano_do_aluno(aluno, escola):
    """Ano escolhido ou o da turma do aluno; sem turma, o último com matrícula ou notas; só depois o ano activo."""
    turma = getattr(aluno, 'turma', None)
    ano = str(getattr(aluno, '_ano_documento', '') or getattr(turma, 'ano_letivo', '') or '').strip()
    if ano:
        return ano

    from apps.notas.models import Nota
    from apps.percurso.models import Matricula
    anos = set(Matricula.objects.filter(aluno=aluno, escola=escola).values_list('ano_lectivo', flat=True))
    anos |= set(Nota.objects.filter(aluno=aluno, escola=escola).values_list('turma__ano_letivo', flat=True))
    anos = [str(a) for a in anos if a]
    return max(anos) if anos else str(escola.ano_letivo_ativo or '')


def do_ano_da_turma(aluno, notas):
    """Só as notas do ano do documento, para não misturar anos (sem ano conhecido, ficam todas)."""
    turma = getattr(aluno, 'turma', None)
    ano = str(getattr(aluno, '_ano_documento', '') or getattr(turma, 'ano_letivo', '') or '').strip()
    if not ano:
        return list(notas)
    return [n for n in notas if not n.turma_id or str(n.turma.ano_letivo) == ano]
