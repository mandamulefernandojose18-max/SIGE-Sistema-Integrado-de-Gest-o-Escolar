"""GET /api/v1/escola-admin/prontidao — estado de configuração da escola por sector."""
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.utils.tenant import get_tenant_escola

from . import prontidao


class PerfisDeGestao(BasePermission):
    """Direcção, Sector Pedagógico, Secretaria e Finanças. Professores e alunos não têm este painel."""
    message = 'O estado de configuração é da Direcção, do Sector Pedagógico, da Secretaria e das Finanças.'

    def has_permission(self, request, view):
        user = request.user
        return bool(prontidao.sector_do_perfil(getattr(user, 'role', '')) or getattr(user, 'is_superuser', False))


class ProntidaoView(APIView):
    permission_classes = [IsAuthenticated, PerfisDeGestao]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        role = 'SUPERADMIN' if getattr(request.user, 'is_superuser', False) else getattr(request.user, 'role', '')
        dados = prontidao.avaliar(escola, role, (request.query_params.get('sector') or '').strip().lower() or None)
        if dados is None:
            return Response({'success': False, 'message': PerfisDeGestao.message}, status=status.HTTP_403_FORBIDDEN)
        return Response({'success': True, 'data': dados})
