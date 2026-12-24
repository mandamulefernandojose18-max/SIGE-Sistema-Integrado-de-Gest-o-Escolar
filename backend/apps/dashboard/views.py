from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Sum
from django.utils import timezone
from django.core.exceptions import ValidationError

from apps.alunos.models import Aluno
from apps.professores.models import Professor
from apps.turmas.models import Turma
from apps.disciplinas.models import Disciplina
from apps.pagamentos.models import Pagamento
from apps.tenants.models import Escola
from common.utils.tenant import get_tenant_escola
from apps.alunos.educando import aluno_alvo_id
from .sintese import PAINEL_POR_ROLE, sintese
from .escola import resumo_da_escola

class SintesePortalView(APIView):
    """Síntese do portal do utilizador: um número real por cada página a que o seu perfil tem acesso."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        role = getattr(request.user, 'role', '')
        painel = PAINEL_POR_ROLE.get(role)
        if not painel:
            return Response({'success': False, 'message': 'Perfil sem portal.'}, status=403)
        escola = get_tenant_escola(request)
        if role == 'SUPERADMIN' and escola:
            painel = 'painel-escola'   # o Super Admin está a inspeccionar uma escola
        if painel != 'painel-superadmin' and not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=403)

        ano = (request.query_params.get('ano_letivo') or '').strip()[:10]
        if not ano or ano == 'TODOS':
            ano = getattr(escola, 'ano_letivo_ativo', None) or timezone.localdate().year

        aluno = None
        if painel == 'painel-aluno':
            aluno_id = aluno_alvo_id(request)   # encarregado: o educando escolhido (validado)
            if aluno_id:
                aluno = Aluno.objects.select_related('turma').filter(id=aluno_id, escola=escola).first()
            if not aluno:
                return Response({'success': False, 'message': 'Aluno não encontrado.'}, status=404)

        return Response({'success': True, 'data': sintese(painel, request.user, escola, str(ano), aluno)})


class EscolaResumoView(APIView):
    """Super Admin: utilizadores por perfil e assinatura do sistema de uma instituição (?id=)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if getattr(request.user, 'role', '') != 'SUPERADMIN':
            return Response({'success': False, 'message': 'Reservado ao Super Admin.'}, status=403)
        try:
            escola = Escola.objects.filter(id=request.query_params.get('id') or None).first()
        except (ValueError, ValidationError):
            escola = None
        if not escola:
            return Response({'success': False, 'message': 'Instituição não encontrada.'}, status=404)
        return Response({'success': True, 'data': resumo_da_escola(escola)})


class DashboardOverviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        escola = get_tenant_escola(request)
        is_super = getattr(request.user, 'role', '') == 'SUPERADMIN'

        if not escola and is_super:
            total_alunos_todos = Aluno.objects.count()
            total_alunos_ativos = Aluno.objects.filter(status='ATIVO').count()
            total_professores = Professor.objects.filter(ativo=True).count()
            total_turmas = Turma.objects.count()
            total_disciplinas = Disciplina.objects.count()

            p_pagos = Pagamento.objects.filter(status='PAGO').aggregate(s=Sum('valor_pago'))['s'] or 0
            p_pendentes = Pagamento.objects.filter(status='PENDENTE').aggregate(s=Sum('valor'))['s'] or 0

            indicadores = {
                'totalAlunos': total_alunos_todos,
                'alunosAtivos': total_alunos_ativos,
                'totalProfessores': total_professores,
                'totalRecebido': float(p_pagos),
                'totalPendente': float(p_pendentes),
            }

            return Response({
                'success': True,
                'data': {
                    'escola': {
                        'nome': 'Visão Master SaaS (Todas as Escolas)',
                        'anoLetivo': str(timezone.localdate().year),
                        'trimestre': '',
                        'status': 'ATIVA',
                        'diasRestantesAssinatura': None
                    },
                    'indicadores': indicadores,
                    'totalAlunos': total_alunos_todos,
                    'alunosAtivos': total_alunos_ativos,
                    'totalProfessores': total_professores,
                    'totalTurmas': total_turmas,
                    'totalDisciplinas': total_disciplinas,
                    'propinasRecebidas': float(p_pagos),
                    'propinasPendentes': float(p_pendentes),
                }
            })

        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'})

        total_alunos_todos = Aluno.objects.filter(escola=escola).count()
        total_alunos_ativos = Aluno.objects.filter(escola=escola, status='ATIVO').count()
        total_professores = Professor.objects.filter(escola=escola, ativo=True).count()
        total_turmas = Turma.objects.filter(escola=escola, ano_letivo=escola.ano_letivo_ativo).count()
        total_disciplinas = Disciplina.objects.filter(escola=escola).count()

        p_pagos = Pagamento.objects.filter(escola=escola, status='PAGO').aggregate(s=Sum('valor_pago'))['s'] or 0
        p_pendentes = Pagamento.objects.filter(escola=escola, status='PENDENTE').aggregate(s=Sum('valor'))['s'] or 0

        # Totais financeiros só para Direcção, Secretaria e Finanças; o professor e o DAP não os recebem.
        financeiro_oculto = getattr(request.user, 'role', '') in ('PROFESSOR', 'DAP')

        dias_restantes = 0
        ass_ativa = escola.assinaturas.order_by('-data_fim').first()
        if ass_ativa and ass_ativa.data_fim:
            diff = (ass_ativa.data_fim - timezone.now()).days
            dias_restantes = max(0, diff)

        indicadores = {
            'totalAlunos': total_alunos_todos,
            'alunosAtivos': total_alunos_ativos,
            'totalProfessores': total_professores,
            'totalRecebido': float(p_pagos),
            'totalPendente': float(p_pendentes),
        }

        data = {
            'escola': {
                'nome': escola.nome,
                'anoLetivo': escola.ano_letivo_ativo,
                'trimestre': escola.trimestre_ativo,
                'status': escola.status,
                'diasRestantesAssinatura': dias_restantes
            },
            'indicadores': indicadores,
            'totalAlunos': total_alunos_todos,
            'alunosAtivos': total_alunos_ativos,
            'totalProfessores': total_professores,
            'totalTurmas': total_turmas,
            'totalDisciplinas': total_disciplinas,
            'propinasRecebidas': float(p_pagos),
            'propinasPendentes': float(p_pendentes),
        }
        if financeiro_oculto:
            for chave in ('totalRecebido', 'totalPendente'):
                indicadores.pop(chave, None)
            data.pop('propinasRecebidas', None)
            data.pop('propinasPendentes', None)
            data['financeiroOculto'] = True
        return Response({'success': True, 'data': data})

