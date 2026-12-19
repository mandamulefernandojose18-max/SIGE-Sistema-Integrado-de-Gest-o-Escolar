from django.db.models import Count
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions.perfis import DIRECCAO, _perfil
from common.utils.tenant import get_tenant_escola

from .models import ItemLixeira, DIAS_RETENCAO
from .services import eliminar_definitivo, purgar_expirados, restaurar_item


class _SoDireccao(IsAuthenticated):
    message = 'A lixeira é exclusiva da Direcção da escola.'

    def has_permission(self, request, view):
        user = request.user
        return super().has_permission(request, view) and (
            getattr(user, 'is_superuser', False) or _perfil(user) in DIRECCAO)


def _base(request):
    """Itens da escola activa (isolamento por tenant). Super admin sem escola escolhida vê só o que não tem escola."""
    escola = get_tenant_escola(request)
    if escola:
        return ItemLixeira.objects.filter(escola=escola), escola
    if getattr(request.user, 'role', '') == 'SUPERADMIN':
        return ItemLixeira.objects.filter(escola__isnull=True), None
    return ItemLixeira.objects.none(), None


def _ser(i):
    return {'id': str(i.id), 'modulo': i.modulo, 'modelo': i.modelo, 'titulo': i.titulo, 'detalhe': i.detalhe,
            'total_registos': i.total_registos, 'eliminado_em': i.eliminado_em, 'eliminado_por': i.eliminado_por,
            'expira_em': i.expira_em}


class LixeiraListaView(APIView):
    """GET ?modulo=&q=&pagina=  — paginado (n itens sem limite); DELETE esvazia a lixeira da escola."""
    permission_classes = [_SoDireccao]
    TAM = 25

    def get(self, request):
        qs, escola = _base(request)
        purgar_expirados(escola)
        modulos = list(qs.values('modulo').annotate(n=Count('id')).order_by('modulo'))
        modulo = request.query_params.get('modulo')
        q = (request.query_params.get('q') or '').strip()
        if modulo:
            qs = qs.filter(modulo=modulo)
        if q:
            qs = qs.filter(titulo__icontains=q)
        total = qs.count()
        try:
            pagina = max(1, int(request.query_params.get('pagina') or 1))
        except ValueError:
            pagina = 1
        itens = qs.defer('dados')[(pagina - 1) * self.TAM: pagina * self.TAM]
        return Response({'success': True, 'data': {
            'itens': [_ser(i) for i in itens], 'total': total, 'pagina': pagina, 'tamanho': self.TAM,
            'modulos': [{'modulo': m['modulo'], 'total': m['n']} for m in modulos], 'dias_retencao': DIAS_RETENCAO}})

    def delete(self, request):
        qs, _ = _base(request)
        n, _d = qs.delete()
        return Response({'success': True, 'message': 'Lixeira esvaziada.' if n else 'A lixeira já está vazia.'})


class LixeiraRestaurarView(APIView):
    permission_classes = [_SoDireccao]

    def post(self, request, item_id):
        item = _base(request)[0].filter(id=item_id).first()
        if not item:
            return Response({'success': False, 'message': 'Item não encontrado na lixeira.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            alunos = restaurar_item(item)
        except ValueError as e:
            return Response({'success': False, 'message': str(e)}, status=status.HTTP_409_CONFLICT)
        mensagem = 'Item restaurado com sucesso.'
        if alunos is not None:
            mensagem += f' Alunos colocados de novo na turma: {alunos}.'
        return Response({'success': True, 'message': mensagem})


class LixeiraItemView(APIView):
    permission_classes = [_SoDireccao]

    def delete(self, request, item_id):
        item = _base(request)[0].filter(id=item_id).first()
        if not item:
            return Response({'success': False, 'message': 'Item não encontrado na lixeira.'}, status=status.HTTP_404_NOT_FOUND)
        eliminar_definitivo(item)
        return Response({'success': True, 'message': 'Item eliminado definitivamente.'})
