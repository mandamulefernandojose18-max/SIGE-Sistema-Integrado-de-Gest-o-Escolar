"""Secção / Área do aluno: histórico com reposição, alunos sem área e áreas a confirmar."""
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.disciplinas import plano
from apps.turmas.models import Turma
from common.permissions.perfis import DIRECCAO, PEDAGOGICA, SECRETARIA
from common.utils.tenant import get_tenant_escola

from . import historico
from .area import GERAL, areas_possiveis, especifica, exige_area, por_definir
from .models import Aluno


def _recusa(mensagem, codigo=status.HTTP_400_BAD_REQUEST):
    return Response({'success': False, 'message': mensagem}, status=codigo)


def _pode_consultar(user):
    return getattr(user, 'is_superuser', False) or getattr(user, 'role', '') in DIRECCAO | SECRETARIA | PEDAGOGICA


def _linha(aluno, **extra):
    turma = aluno.turma
    return {'id': str(aluno.id), 'nome': f'{aluno.nome} {aluno.apelido or ""}'.strip(), 'matricula': aluno.matricula,
            'classe': aluno.classe or '', 'turma_id': str(turma.id) if turma else '',
            'turma': turma.nome if turma else '', 'area': aluno.area if especifica(aluno.area) else '', **extra}


def _adivinhada(escola, classe, cache):
    """O que o sistema antigo escrevia sozinho na 11ª e na 12ª quando ninguém escolhia a área."""
    tipo = plano.chave_classe(classe)
    if tipo not in (('C', '11'), ('C', '12')):
        return set()
    if tipo not in cache:
        from apps.disciplinas.models import Disciplina
        primeira = Disciplina.objects.filter(escola=escola, classe__icontains=tipo[1]).exclude(
            area__in=['', 'Geral', 'Ensino Geral']).values_list('area', flat=True).first()
        cache[tipo] = {a.strip().lower() for a in (primeira, 'Ciências com Geografia') if a}
    return cache[tipo]


def pendentes(escola):
    """(sem área, a confirmar, {classe: áreas possíveis}) dos alunos activos da escola."""
    cache, guesses, sem, suspeitos, areas = {}, {}, [], [], {}
    confirmadas = historico.ids_com_area_confirmada(escola)
    for a in Aluno.objects.filter(escola=escola, status='ATIVO').select_related('turma').order_by('nome', 'apelido'):
        a.escola = escola
        if not exige_area(escola, a.classe, cache):
            continue
        if por_definir(a, cache):
            sem.append(_linha(a))
        elif especifica(a.area) and str(a.id) not in confirmadas:
            actual = a.area.strip().lower()
            da_turma = a.turma.area if a.turma and especifica(a.turma.area) else ''
            if da_turma and da_turma.strip().lower() != actual:
                suspeitos.append(_linha(a, motivo=f'A turma é de {da_turma}'))
            elif (not da_turma and len(areas_possiveis(escola, a.classe, cache)) != 1
                    and actual in _adivinhada(escola, a.classe, guesses)):
                suspeitos.append(_linha(a, motivo='Pode ter sido preenchida pelo sistema'))
            else:
                continue
        else:
            continue
        areas.setdefault(a.classe, areas_possiveis(escola, a.classe, cache))
    return sem, suspeitos, areas


class AreaDoAlunoMixin:
    """Acções do AlunoViewSet sobre a colocação (classe, área, turma). A escrita é da Secretaria (perfis_escrita)."""

    def _alunos_pedidos(self, request):
        escola = get_tenant_escola(request)
        ids = request.data.get('aluno_ids')
        if not escola or not isinstance(ids, list) or not ids:
            return escola, []
        try:
            ids = {uuid.UUID(str(i)) for i in ids}
        except ValueError:
            return escola, []
        alunos = list(Aluno.objects.filter(escola=escola, id__in=ids).select_related('turma'))
        return escola, alunos if len(alunos) == len(ids) else []

    @action(detail=False, methods=['get'], url_path='area-pendentes')
    def area_pendentes(self, request):
        if not _pode_consultar(request.user):
            return _recusa('Sem permissão.', status.HTTP_403_FORBIDDEN)
        escola = get_tenant_escola(request)
        sem, suspeitos, areas = pendentes(escola) if escola else ([], [], {})
        return Response({'success': True, 'data': {'sem_area': sem, 'suspeitos': suspeitos, 'areas': areas}})

    @action(detail=False, methods=['post'], url_path='atribuir-area')
    def atribuir_area(self, request):
        escola, alunos = self._alunos_pedidos(request)
        area = ' '.join(str(request.data.get('area') or '').split())
        if not alunos:
            return _recusa('Seleccione os alunos.')
        if not especifica(area):
            return _recusa('Escolha a Secção / Área.')
        for classe in {a.classe for a in alunos}:
            ok, mensagem = plano.area_valida_para_classe(escola, classe, area)
            if not ok:
                return _recusa(mensagem)
        with transaction.atomic():
            for aluno in alunos:
                aluno.area = area
                try:
                    aluno.save()
                except ValidationError as erro:
                    transaction.set_rollback(True)
                    return _recusa(f'Corrija primeiro a ficha de {aluno.nome}: {"; ".join(erro.messages)}')
                historico.registar(aluno, historico.CONFIRMADA, descricao=f'Área atribuída a {aluno.nome}')
        return Response({'success': True, 'message': f'{area} atribuída a {len(alunos)} aluno(s).'})

    @action(detail=False, methods=['post'], url_path='confirmar-area')
    def confirmar_area(self, request):
        _, alunos = self._alunos_pedidos(request)
        if not alunos or any(not especifica(a.area) or a.area == GERAL for a in alunos):
            return _recusa('Seleccione os alunos a confirmar.')
        for aluno in alunos:
            historico.registar(aluno, historico.CONFIRMADA, depois={'area': aluno.area},
                               descricao=f'Área confirmada para {aluno.nome}')
        return Response({'success': True, 'message': f'Área confirmada em {len(alunos)} aluno(s).'})

    @action(detail=True, methods=['get'], url_path='historico-colocacao')
    def historico_colocacao(self, request, pk=None):
        if not _pode_consultar(request.user):
            return _recusa('Sem permissão.', status.HTTP_403_FORBIDDEN)
        dados = [{'id': str(r.id), 'quando': r.created_at.isoformat(), 'quem': r.usuario_nome,
                  'confirmacao': r.acao == historico.CONFIRMADA, 'descricao': r.descricao,
                  'antes': r.detalhes_antes, 'depois': r.detalhes_depois}
                 for r in historico.do_aluno(self.get_object())]
        return Response({'success': True, 'data': dados})

    @action(detail=True, methods=['post'], url_path='repor-colocacao')
    def repor_colocacao(self, request, pk=None):
        """Volta a pôr o aluno como estava antes da mudança escolhida (a reposição fica também no histórico)."""
        aluno = self.get_object()
        registo = next((r for r in historico.do_aluno(aluno, limite=500)
                        if str(r.id) == str(request.data.get('registo_id'))), None)
        antes = registo.detalhes_antes if registo else None
        if not antes:
            return _recusa('Registo não encontrado.', status.HTTP_404_NOT_FOUND)
        turma = None
        if antes.get('turma_id'):
            turma = Turma.objects.filter(id=antes['turma_id'], escola=aluno.escola).first()
            if not turma:
                return _recusa(f"A turma {antes.get('turma')} já não existe.")
        aluno.turma = turma
        aluno.classe = antes.get('classe') or aluno.classe
        aluno.area = antes.get('area') or ''
        try:
            aluno.save()
        except ValidationError as erro:
            return _recusa(f'Corrija primeiro a ficha do aluno: {"; ".join(erro.messages)}')
        return Response({'success': True, 'message': 'Colocação anterior reposta.'})
