"""Quem pode ser enturmado no ano lectivo activo, e com que classe e área.

O ano é sempre o activo da escola. O aluno antigo só entra pela matrícula definitiva desse ano (a classe vem do
resultado lançado ou da renovação, nunca do cadastro antigo); quem nunca frequentou entra pelo cadastro.
"""
import datetime

from apps.alunos.area import especifica  # também usado pelas views
from apps.alunos.models import Aluno


def ano_activo(escola):
    ano = str(getattr(escola, 'ano_letivo_ativo', '') or '').strip()
    return ano if len(ano) == 4 and ano.isdigit() else str(datetime.date.today().year)


def ano_do_pedido(escola, valor):
    """Ano de uma turma nova: o activo da escola, salvo se o pedido indicar um ano concreto."""
    valor = str(valor or '').strip()
    return valor if len(valor) == 4 and valor.isdigit() else ano_activo(escola)


def candidatos(escola):
    """(alunos sem turma no ano activo, antigos que aguardam resultado ou renovação).

    Em cada aluno, `classe` e `area` ficam (só em memória) com os valores a usar na enturmação.
    """
    from apps.notas.models import Nota, NotaExame
    from apps.percurso.models import Matricula

    ano = ano_activo(escola)
    do_ano, anteriores, outros_anos = {}, set(), set()
    for m in Matricula.objects.filter(escola=escola):
        if m.ano_lectivo == ano:
            if m.estado == 'ACTIVA':
                do_ano[m.aluno_id] = m
        elif m.ano_lectivo < ano:
            anteriores.add(m.aluno_id)
        else:
            outros_anos.add(m.aluno_id)
    for modelo in (Nota, NotaExame):
        anteriores |= set(modelo.objects.filter(escola=escola, turma__ano_letivo__lt=ano)
                          .values_list('aluno_id', flat=True))

    elegiveis, aguardam = [], []
    for aluno in Aluno.objects.filter(escola=escola, status='ATIVO').select_related('turma'):
        ano_da_turma = str(aluno.turma.ano_letivo) if aluno.turma else ''
        if ano_da_turma >= ano:      # já tem turma neste ano (ou num posterior)
            continue
        matricula = do_ano.get(aluno.id)
        if matricula and matricula.tipo == 'DEFINITIVA':
            aluno.classe = matricula.classe
            if especifica(matricula.area):
                aluno.area = matricula.area
            elegiveis.append(aluno)
        elif matricula or ano_da_turma or aluno.id in anteriores:
            aguardam.append(aluno)
        elif str(aluno.ano_ingresso or '') <= ano and aluno.id not in outros_anos:
            elegiveis.append(aluno)
    return elegiveis, aguardam


def ocupantes(turma):
    """Lugares tomados: alunos activos da turma e matrículas activas colocadas nela."""
    from apps.percurso.models import Matricula

    ids = set(Aluno.objects.filter(turma=turma, status='ATIVO').values_list('id', flat=True))
    ids |= set(Matricula.objects.filter(turma=turma, estado='ACTIVA').values_list('aluno_id', flat=True))
    return ids


def colocar(aluno, turma):
    """Grava o aluno na turma e acerta a matrícula do ano, se já existir."""
    from apps.percurso.models import Matricula

    aluno.turma = turma
    aluno.save()
    Matricula.objects.filter(aluno=aluno, ano_lectivo=turma.ano_letivo, estado='ACTIVA').update(
        turma=turma, turma_nome=turma.nome)


def recusa_de_lugar(turma, aluno_id=None):
    """Mensagem quando a turma já não tem lugar para este aluno; '' quando cabe."""
    ids = ocupantes(turma)
    if aluno_id not in ids and len(ids) >= turma.capacidade_maxima:
        return f'A {turma.nome} está cheia ({len(ids)} de {turma.capacidade_maxima} lugares).'
    return ''


def turmas_a_criar(total, existentes, capacidade):
    """Turmas novas para `total` alunos, depois de ocupar as vagas das que já existem (prévia e formação)."""
    livres = sum(max(0, (t.capacidade_maxima or capacidade) - len(ocupantes(t))) for t in existentes)
    return -(-(total - livres) // capacidade) if total > livres else 0


def turma_incompleta(escola, classe, area, ano):
    """2.º Ciclo: a turma desta Secção / Área que ainda não atingiu o número máximo (None nas outras classes).

    Enquanto existir, não se forma a turma seguinte dessa área.
    """
    from apps.disciplinas import ciclo2
    from apps.turmas.models import Turma

    if not ciclo2.e_2ciclo(classe) or not especifica(area):
        return None
    alvo = str(area).strip().lower()
    for turma in Turma.objects.filter(escola=escola, grau_ano__iexact=str(classe).strip(), ano_letivo=ano):
        if (turma.area or '').strip().lower() == alvo and len(ocupantes(turma)) < turma.capacidade_maxima:
            return turma
    return None


def mensagem_turma_incompleta(turma):
    return (f'A {turma.nome} da área «{turma.area}» tem {len(ocupantes(turma))} de {turma.capacidade_maxima} alunos: '
            'complete-a antes de formar a turma seguinte nesta área.')


def aviso_de_pendentes(aguardam, ano):
    if not aguardam:
        return ''
    return (f' {aguardam} aluno(s) de anos anteriores sem matrícula em {ano}: '
            'lance o resultado ou renove a matrícula no Percurso.')
