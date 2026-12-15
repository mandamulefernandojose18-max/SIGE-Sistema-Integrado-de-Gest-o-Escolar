"""Quem escreve em cada recurso, a partir da matriz oficial (common/permissions/matriz.py).

A Direcção (Super Admin, Administrador e Director) mantém o que já fazia; os outros perfis só escrevem o que a
vista declarar. Uma escrita não declarada é recusada.
"""
from functools import wraps

from rest_framework.permissions import SAFE_METHODS, BasePermission

DIRECCAO = frozenset({'SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'})
SECRETARIA = frozenset({'SECRETARIA', 'CHEFE_SECRETARIA'})
PEDAGOGICA = frozenset({'DAP'})
FINANCAS = frozenset({'FINANCEIRO'})
EQUIPA = DIRECCAO | SECRETARIA | PEDAGOGICA | FINANCAS | frozenset({'PROFESSOR'})


def _perfil(user):
    return getattr(user, 'role', '')


def so_do_portal(restringir):
    """Decora um get_queryset: para ALUNO/ENCARREGADO aplica restringir(queryset, ids_dos_educandos)."""
    def decorar(metodo):
        @wraps(metodo)
        def get_queryset(self):
            qs = metodo(self)
            if _perfil(self.request.user) not in ('ALUNO', 'ENCARREGADO'):
                return qs
            from apps.alunos.educando import educandos_ids
            return restringir(qs, educandos_ids(self.request.user))
        return get_queryset
    return decorar


def turmas_dos(ids):
    from apps.alunos.models import Aluno
    return Aluno.objects.filter(id__in=ids).values('turma_id')


# ---------------------------------------------------------------------------------------------------------
# Âmbito dentro da escola (matriz oficial: 'V_TURMA' do professor; o Financeiro não vê dados pedagógicos)
# ---------------------------------------------------------------------------------------------------------
PERFIS_FINANCEIROS = DIRECCAO | SECRETARIA | FINANCAS   # propinas e totais financeiros (matriz: propinas_pagamentos)


def _sem_ambito_pedagogico(user):
    """O Financeiro não vê notas, pautas, boletins nem fichas (matriz: notas_medias e pautas_boletins sem acesso)."""
    return _perfil(user) in FINANCAS


def turmas_do_professor(user):
    """Ids das turmas onde o professor está alocado ou é director de turma/de classe."""
    pid = getattr(user, 'professor_id', None)
    if not pid:
        return set()
    from apps.professores.models import AlocacaoDocente
    from apps.turmas.models import Turma
    ids = set(AlocacaoDocente.objects.filter(professor_id=pid).values_list('turma_id', flat=True))
    ids |= set(Turma.objects.filter(director_turma_id=pid).values_list('id', flat=True))
    return ids


def pode_ver_turma(user, turma_id):
    """Dentro da escola: o Financeiro não vê turmas pedagógicas; o professor só as suas; os restantes perfis da equipa vêem todas."""
    if getattr(user, 'is_superuser', False):
        return True
    perfil = _perfil(user)
    if perfil in FINANCAS:
        return False
    if perfil == 'PROFESSOR':
        return turma_id is not None and str(turma_id) in {str(t) for t in turmas_do_professor(user)}
    return True


def pode_ver_aluno(user, aluno):
    """Mesma regra de `pode_ver_turma`, aplicada à turma do aluno (aluno sem turma: só o que não é de professor/financeiro)."""
    if getattr(user, 'is_superuser', False):
        return True
    perfil = _perfil(user)
    if perfil in FINANCAS:
        return False
    if perfil == 'PROFESSOR':
        return aluno.turma_id is not None and pode_ver_turma(user, aluno.turma_id)
    return True


def so_do_professor(campo_turma):
    """Decora um get_queryset: o PROFESSOR só vê os registos das suas turmas; o FINANCEIRO não vê nenhum."""
    def decorar(metodo):
        @wraps(metodo)
        def get_queryset(self):
            qs = metodo(self)
            perfil = _perfil(self.request.user)
            if perfil in FINANCAS:
                return qs.none()
            if perfil == 'PROFESSOR':
                return qs.filter(**{f'{campo_turma}__in': turmas_do_professor(self.request.user)})
            return qs
        return get_queryset
    return decorar


class PorPerfil(BasePermission):
    """Atributos da vista:

    perfis_escrita     perfis (além da Direcção) que criam, editam e apagam
    perfis_por_accao   {acção: perfis} quando uma acção tem regra própria
    perfis_leitura     se definido, só estes (e a Direcção) consultam
    campo_dono         se definido, quem não é da Direcção nem está em perfis_sem_dono só altera o que é seu:
                       'professor_id' (compara com o professor da conta) ou 'autor_id' (compara com a conta)
    bloqueado_quando   (campo, valor): registo já aprovado só é alterado ou apagado pela Direcção
    """
    message = 'O seu perfil não tem permissão para esta operação.'

    def has_permission(self, request, view):
        user = request.user
        if getattr(user, 'is_superuser', False) or _perfil(user) in DIRECCAO:
            return True
        if request.method in SAFE_METHODS:
            leitura = getattr(view, 'perfis_leitura', None)
            return leitura is None or _perfil(user) in leitura
        por_accao = getattr(view, 'perfis_por_accao', {})
        permitidos = por_accao.get(getattr(view, 'action', None), getattr(view, 'perfis_escrita', frozenset()))
        return _perfil(user) in permitidos

    def has_object_permission(self, request, view, obj):
        user = request.user
        if (request.method in SAFE_METHODS or getattr(view, 'action', None) not in ('update', 'partial_update', 'destroy')
                or getattr(user, 'is_superuser', False) or _perfil(user) in DIRECCAO):
            return True
        bloqueio = getattr(view, 'bloqueado_quando', None)
        if bloqueio and getattr(obj, bloqueio[0]) == bloqueio[1]:
            return False
        campo = getattr(view, 'campo_dono', None)
        if not campo or _perfil(user) in getattr(view, 'perfis_sem_dono', frozenset()):
            return True
        meu = user.professor_id if campo == 'professor_id' else user.id
        return meu is not None and getattr(obj, campo) == meu


class SoDireccao(BasePermission):
    """Consulta livre para quem a vista já autoriza; escrita só da Direcção."""
    message = 'Esta operação é exclusiva da Direcção da escola.'

    def has_permission(self, request, view):
        user = request.user
        return request.method in SAFE_METHODS or getattr(user, 'is_superuser', False) or _perfil(user) in DIRECCAO


class DireccaoOuPedagogica(BasePermission):
    """Consulta livre para quem a vista já autoriza; escrita da Direcção e do DAP."""
    message = 'Esta operação é exclusiva da Direcção e da Direcção Pedagógica.'

    def has_permission(self, request, view):
        user = request.user
        return request.method in SAFE_METHODS or getattr(user, 'is_superuser', False) or _perfil(user) in DIRECCAO | PEDAGOGICA
