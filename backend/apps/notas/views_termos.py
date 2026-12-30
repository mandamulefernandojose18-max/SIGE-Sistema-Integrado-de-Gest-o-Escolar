"""
SIGEIMA — Termos de Exame (Direcção, DAP e Secretaria).

  GET /api/v1/notas/termos-exame/?ano=                         turmas de exame da escola
  GET /api/v1/notas/termos-exame/?ano=&turma=                  candidatos da turma (com o n.º do termo, se já tiver)
  GET /api/v1/notas/termos-exame/pdf/?turma=&anoLetivo=&aluno= PDF (um termo por folha); exige carimbo=sim|nao

O número do termo é atribuído na primeira emissão e mantém-se nas seguintes.
"""
import re
import uuid

from django.db import transaction
from django.http import HttpResponse
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.audit import registrar_auditoria
from apps.accounts.models import Usuario
from apps.certificados.carimbo import decidir_carimbo
from apps.documentos.services.pdf_service import DocumentoSemLogoError
from apps.pautas.services import turma_tem_exame
from apps.turmas.models import Turma
from common.utils.tenant import get_tenant_escola

from . import termos_servico as svc
from .termos_pdf import gerar_termos_exame_pdf

PERFIS_TERMOS = {'SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA'}


class PodeEmitirTermos(BasePermission):
    message = 'Os Termos de Exame são emitidos pela Direcção, pelo Director Pedagógico ou pela Secretaria.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, 'role', '') in PERFIS_TERMOS)


def _erro(msg, status=400):
    return Response({'success': False, 'message': msg, 'detail': msg}, status=status)


def _ano(request, escola):
    return str(request.query_params.get('anoLetivo') or request.query_params.get('ano') or escola.ano_letivo_ativo)


def _turma(escola, valor):
    try:
        return Turma.objects.filter(escola=escola, id=uuid.UUID(str(valor))).first()
    except ValueError:
        return None


def _chefe_secretaria(escola):
    u = Usuario.objects.filter(escola=escola, role='CHEFE_SECRETARIA', ativo=True).order_by('date_joined').first()
    if u:
        genero = str(u.genero or '').strip().upper()[:1]
        return ('O Chefe da Secretaria' if genero == 'M' else 'A Chefe da Secretaria'), u.nome
    return 'O Chefe da Secretaria', (escola.chefe_secretaria_nome or '').strip()


def assinantes(escola):
    return [('O Presidente do Júri', ''), _chefe_secretaria(escola),
            ('O Director da Escola', (escola.director_nome or '').strip())]


class TermosExameView(APIView):
    permission_classes = [IsAuthenticated, PodeEmitirTermos]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return _erro('Escola não identificada.')
        ano = _ano(request, escola)
        turma_id = request.query_params.get('turma')
        if not turma_id:
            turmas = [t for t in Turma.objects.filter(escola=escola, ano_letivo=ano).order_by('grau_ano', 'nome')
                      if turma_tem_exame(t, escola)]
            return Response({'success': True, 'data': {'ano': ano, 'turmas': [
                {'id': str(t.id), 'nome': t.nome, 'classe': t.grau_ano, 'area': t.area or ''} for t in turmas]}})

        turma = _turma(escola, turma_id)
        if not turma:
            return _erro('Turma não encontrada nesta escola.', 404)
        try:
            candidatos, sem_direito = svc.candidatos_da_turma(turma, ano)
        except svc.ErroTermo as e:
            return _erro(str(e))
        numeros = svc.numeros_existentes(escola, ano, [c['aluno'].id for c in candidatos])
        return Response({'success': True, 'data': {
            'ano': ano,
            'sem_direito': sem_direito,
            'candidatos': [{'id': str(c['aluno'].id), 'nome': c['nome'], 'matricula': c['aluno'].matricula,
                            'numero': numeros.get(str(c['aluno'].id)), 'pendente': c['pendente']}
                           for c in candidatos],
        }})


class TermosExamePDFView(APIView):
    permission_classes = [IsAuthenticated, PodeEmitirTermos]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return _erro('Escola não identificada.')
        ano = _ano(request, escola)
        turma = _turma(escola, request.query_params.get('turma'))
        if not turma:
            return _erro('Seleccione a turma.', 404)
        try:
            candidatos, _ = svc.candidatos_da_turma(turma, ano)
        except svc.ErroTermo as e:
            return _erro(str(e))
        aluno_id = request.query_params.get('aluno')
        if aluno_id:
            candidatos = [c for c in candidatos if str(c['aluno'].id) == aluno_id]
        if not candidatos:
            return _erro('Não há candidatos admitidos a exame para esta selecção.')

        decidir_carimbo(request)        # 409 antes de numerar: cancelar não gasta números (o middleware carimba)
        try:
            with transaction.atomic():  # a numeração só fica gravada se o documento for produzido
                numeros, novos = svc.atribuir_numeros(escola, turma, ano, candidatos, request.user.nome)
                pdf = gerar_termos_exame_pdf(escola, turma, ano, candidatos, numeros, assinantes(escola))
        except DocumentoSemLogoError as e:
            return _erro(str(e), 409)

        if novos:
            registrar_auditoria(
                request.user, escola, 'TERMO_EXAME', 'CRIACAO', turma.id,
                f'{novos} Termo(s) de Exame {ano} registado(s) no livro (turma {turma.nome})',
                ip=request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or '127.0.0.1')

        nome = re.sub(r'[^\w\-]', '_', candidatos[0]['nome'] if aluno_id else turma.nome)
        resposta = HttpResponse(pdf, content_type='application/pdf')
        resposta['Content-Disposition'] = f'attachment; filename="Termos_Exame_{nome}_{ano}.pdf"'
        return resposta
