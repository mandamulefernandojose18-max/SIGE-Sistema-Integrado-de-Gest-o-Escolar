"""Avisos de «horário actualizado» a cada portal. Só o horário vigente avisa: rascunhos não incomodam ninguém."""
import datetime as dt

from django.utils import timezone

from common.permissions.perfis import DIRECCAO, PEDAGOGICA, SECRETARIA

from .models import PublicacaoHorario, Turma, VistoHorario

VEEM_TUDO = DIRECCAO | PEDAGOGICA | SECRETARIA
JANELA_DIAS = 60


def registar(escola, ano, turmas_ids, professores_ids, user):
    turmas = sorted({str(t) for t in turmas_ids if t})
    if not turmas:
        return None
    nomes = list(Turma.objects.filter(escola=escola, id__in=turmas).order_by('grau_ano', 'nome').values_list('grau_ano', 'nome'))
    descricao = (f'Horário actualizado: {nomes[0][0]} · {nomes[0][1]}.' if len(nomes) == 1
                 else f'Horário actualizado em {len(nomes)} turmas.')
    return PublicacaoHorario.objects.create(
        escola=escola, ano_letivo=ano, turmas=turmas,
        professores=sorted({str(p) for p in professores_ids if p}), descricao=descricao,
        publicado_por=(getattr(user, 'nome', '') or '')[:255])


def _diz_respeito(user):
    """Função que diz se uma publicação interessa a este utilizador; None se o perfil não recebe avisos."""
    perfil = getattr(user, 'role', '')
    if perfil in VEEM_TUDO:
        return lambda p: True
    if perfil == 'PROFESSOR':
        pid = str(getattr(user, 'professor_id', None) or '')
        return lambda p: bool(pid) and pid in p.professores
    if perfil in ('ALUNO', 'ENCARREGADO'):
        from apps.alunos.educando import educandos_ids
        from apps.alunos.models import Aluno
        turmas = {str(t) for t in Aluno.objects.filter(id__in=educandos_ids(user)).values_list('turma_id', flat=True) if t}
        return lambda p: bool(turmas.intersection(p.turmas))
    return None


def _descricao_para(user, publicacao):
    """O professor e o portal só ouvem falar do que é seu, não do número de turmas da escola."""
    perfil = getattr(user, 'role', '')
    if perfil == 'PROFESSOR':
        return 'O seu horário foi actualizado.'
    if perfil in ('ALUNO', 'ENCARREGADO'):
        return 'O horário da turma foi actualizado.'
    return publicacao.descricao


def novidades(user, escola):
    """{'total': n, 'itens': [...]} publicações que este utilizador ainda não viu."""
    interessa = _diz_respeito(user)
    if interessa is None or escola is None:
        return {'total': 0, 'itens': []}
    visto = VistoHorario.objects.filter(usuario=user).values_list('visto_em', flat=True).first()
    desde = timezone.now() - dt.timedelta(days=JANELA_DIAS)
    qs = PublicacaoHorario.objects.filter(escola=escola, publicado_em__gt=max(visto, desde) if visto else desde)
    itens = [p for p in qs[:200] if interessa(p)]
    return {'total': len(itens), 'itens': [
        {'descricao': _descricao_para(user, p),'por': p.publicado_por, 'em': timezone.localtime(p.publicado_em).strftime('%d/%m/%Y %H:%M')}
        for p in itens[:5]]}


def marcar_visto(user):
    VistoHorario.objects.update_or_create(usuario=user, defaults={'visto_em': timezone.now()})


def ultima_actualizacao(escola, turma_id=None, professor_id=None):
    """Data/hora da última publicação que tocou nesta turma ou neste professor (texto) ou ''."""
    for p in PublicacaoHorario.objects.filter(escola=escola)[:300]:
        if (turma_id and str(turma_id) in p.turmas) or (professor_id and str(professor_id) in p.professores) or not (turma_id or professor_id):
            return timezone.localtime(p.publicado_em).strftime('%d/%m/%Y %H:%M')
    return ''
