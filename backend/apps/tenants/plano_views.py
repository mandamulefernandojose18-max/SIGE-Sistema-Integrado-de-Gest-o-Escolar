"""O plano da escola para a própria escola: /api/v1/saas/meu-plano e /api/v1/saas/pedir-mudanca-plano."""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.utils.tenant import get_tenant_escola

from .plano_info import dados_plano, pedir_mudanca


class MeuPlanoView(APIView):
    """Plano, funcionalidades, catálogo e (só para a Direcção) assinatura, uso dos limites; para todos, se a escola está só em visualização (subscrição expirada)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            # Super Admin sem escola escolhida: não há plano a mostrar.
            return Response({'success': True, 'data': None})
        return Response({'success': True, 'data': dados_plano(escola, request.user)})


class PedirMudancaPlanoView(APIView):
    """A Direcção da escola pede ao Super Admin uma funcionalidade que o plano não inclui."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if getattr(request.user, 'role', '') not in ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'):
            return Response({'success': False, 'message': 'Só a Direcção da escola pode pedir a mudança de plano.'},
                            status=status.HTTP_403_FORBIDDEN)
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)
        ok, texto = pedir_mudanca(escola, request.user, str(request.data.get('funcionalidade') or ''),
                                  str(request.data.get('mensagem') or ''))
        return Response({'success': ok, 'message': texto}, status=status.HTTP_200_OK if ok else status.HTTP_400_BAD_REQUEST)
