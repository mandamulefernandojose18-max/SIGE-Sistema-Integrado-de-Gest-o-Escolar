"""«Notificar»: quem fica bloqueado avisa o sector que tem de fazer o cadastro.

O cliente envia só a chave do que falta; o destino, o texto e a página onde se resolve são decididos aqui
(não há mensagens livres entre portais).
"""
from datetime import timedelta

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.utils.tenant import get_tenant_escola

from . import prontidao
from .models import AvisoSector

# chave: (sectores que resolvem, o que falta, página onde se resolve). Espelha FONTES de sigeima-dependencias.js.
ASSUNTOS = {
    'classes': (('direccao', 'pedagogico'), 'o cadastro das Classes', 'plano-curricular'),
    'disciplinas': (('direccao', 'pedagogico'), 'o cadastro das Disciplinas', 'plano-curricular'),
    'turmas': (('pedagogico', 'direccao'), 'o cadastro das Turmas', 'turmas'),
    'alunos': (('secretaria',), 'o cadastro dos Alunos', 'alunos'),
    'professores': (('secretaria',), 'o cadastro dos Professores', 'cadastro-professores'),
    'atribuicoes': (('pedagogico',), 'a atribuição de Turmas e Disciplinas', 'professores'),
    'escolas': (('superadmin',), 'o cadastro das Escolas', 'saas'),
    'contas_pagamento': (('financas', 'direccao'), 'o cadastro das contas de pagamento', 'contas-pagamento'),
}
NOMES = {**prontidao.SECTORES, 'superadmin': 'Super Administrador'}
MAX_POR_DIA = 20


def _papel(user):
    return 'SUPERADMIN' if getattr(user, 'is_superuser', False) else getattr(user, 'role', '')


def sector_que_recebe(user):
    """Sector cujos avisos o utilizador vê (None: professores e portal só enviam)."""
    papel = _papel(user)
    return 'superadmin' if papel == 'SUPERADMIN' else prontidao.sector_do_perfil(papel)


def _assunto(user, escola, chave):
    """(sectores, o que falta, página) ou None se o perfil não pode enviar este assunto."""
    papel = _papel(user)
    if papel in ('ALUNO', 'ENCARREGADO'):
        return ASSUNTOS[chave] if chave == 'contas_pagamento' else None
    if chave.startswith('prontidao:'):
        if not prontidao.sector_do_perfil(papel):
            return None
        item = prontidao._calcular(escola).get(chave.split(':', 1)[1])
        if not item or item['estado'] == prontidao.OK:
            return None
        return tuple(item['quem']), item['aguardar'] or item['titulo'], item['onde']['view']
    return ASSUNTOS.get(chave)


class PedidoAvisoSerializer(serializers.Serializer):
    assunto = serializers.CharField(max_length=80)


def _dados(aviso):
    return {'id': str(aviso.id), 'titulo': aviso.titulo, 'pagina': aviso.pagina, 'de': aviso.remetente_nome,
            'de_sector': aviso.remetente_sector, 'escola': aviso.escola.nome,
            'criado_em': timezone.localtime(aviso.criado_em).strftime('%d/%m/%Y às %H:%M')}


class AvisosSectorView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        sector = sector_que_recebe(request.user)
        avisos = AvisoSector.objects.none()
        if sector == 'superadmin':
            avisos = AvisoSector.objects.filter(sector=sector)
        elif sector:
            escola = get_tenant_escola(request)
            if escola:
                avisos = AvisoSector.objects.filter(escola=escola, sector=sector)
        return Response({'success': True, 'data': [_dados(a) for a in avisos.filter(atendido_em=None).select_related('escola')[:50]]})

    @extend_schema(request=PedidoAvisoSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        def recusa(mensagem, codigo=status.HTTP_400_BAD_REQUEST):
            return Response({'success': False, 'message': mensagem}, status=codigo)

        pedido = PedidoAvisoSerializer(data=request.data)
        escola = get_tenant_escola(request)
        if not pedido.is_valid() or not escola:
            return recusa('Não foi possível identificar o que falta.')
        chave = pedido.validated_data['assunto']
        assunto = _assunto(request.user, escola, chave)
        if not assunto:
            return recusa('Não há nada para notificar.')
        sectores, falta, pagina = assunto
        meu = sector_que_recebe(request.user)
        destinos = [s for s in sectores if s != meu]
        if not destinos:
            return recusa('Este cadastro é feito no seu próprio painel.')
        nomes = prontidao._lista(NOMES[s] for s in destinos)
        pendentes = AvisoSector.objects.filter(escola=escola, remetente=request.user, atendido_em=None)
        if pendentes.filter(assunto=chave).exists():
            return Response({'success': True, 'message': f'Já notificou: {nomes} ainda não respondeu.'})
        if AvisoSector.objects.filter(remetente=request.user, criado_em__gte=timezone.now() - timedelta(days=1)).count() >= MAX_POR_DIA:
            return recusa('Já enviou muitas notificações hoje.', status.HTTP_429_TOO_MANY_REQUESTS)
        remetente = getattr(request.user, 'nome', '') or request.user.email
        AvisoSector.objects.bulk_create([
            AvisoSector(escola=escola, sector=s, assunto=chave, titulo=f'Falta {falta}'[:200], pagina=pagina,
                        remetente=request.user, remetente_nome=remetente[:255],
                        remetente_sector=str(request.user.get_role_display())[:60])
            for s in destinos])
        return Response({'success': True, 'message': f'Notificação enviada: {nomes}.'}, status=status.HTTP_201_CREATED)


class AvisoAtendidoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request, pk):
        sector = sector_que_recebe(request.user)
        aviso = AvisoSector.objects.filter(id=pk, sector=sector).first() if sector else None
        if aviso and sector != 'superadmin' and aviso.escola != get_tenant_escola(request):
            aviso = None
        if not aviso:
            return Response({'success': False, 'message': 'Notificação não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        # Resolvido o que faltava, fecham-se todos os pedidos pendentes do mesmo assunto nesta escola.
        pendentes = AvisoSector.objects.filter(escola=aviso.escola, assunto=aviso.assunto, atendido_em=None)
        if aviso.remetente_id is None:   # aviso informativo do sistema: cada sector marca só o seu
            pendentes = pendentes.filter(sector=aviso.sector)
        pendentes.update(
            atendido_em=timezone.now(), atendido_por=(getattr(request.user, 'nome', '') or request.user.email)[:255])
        return Response({'success': True, 'message': 'Marcada como atendida.'})
