"""Categorias e tipos de deficiência da ficha pessoal: geridos pela Direcção da escola (nunca se apagam, só se desactivam)."""
import uuid

from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import CategoriaFuncional, TipoDeficiencia, Usuario
from apps.professores.models import Professor
from common.utils.catalogos_pessoal import categorias_activas, deficiencias_activas, garantir_catalogos
from common.utils.ficha_pessoal import ESTADOS_CIVIS, HABILITACOES
from common.utils.geografia_mocambique import TIPOS_DOCUMENTO
from common.utils.tenant import get_tenant_escola

from .secretaria_views import DIRECCAO_ESCOLA, PERFIS_SECRETARIA, SoDireccaoDaEscola


class DireccaoOuSecretaria(BasePermission):
    """Quem preenche fichas precisa de ler as opções: Direcção, Direcção Pedagógica e Secretaria."""
    message = 'O seu perfil não tem acesso a estas opções.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, 'role', '') in DIRECCAO_ESCOLA + PERFIS_SECRETARIA)


class OpcoesFichaView(APIView):
    """Listas usadas nos formulários de ficha: só o que está activo nos catálogos da escola."""
    permission_classes = [IsAuthenticated, DireccaoOuSecretaria]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'success': True, 'data': {
            'categorias_secretaria': categorias_activas(escola, 'SECRETARIA'),
            'categorias_professor': categorias_activas(escola, 'PROFESSOR'),
            'deficiencias': deficiencias_activas(escola),
            'tipos_documento': TIPOS_DOCUMENTO,
            'estados_civis': ESTADOS_CIVIS,
            'habilitacoes': HABILITACOES,
        }})


def _categoria(c):
    em_uso = Usuario.objects.filter(escola_id=c.escola_id, categoria=c.nome).count() + \
        Professor.objects.filter(escola_id=c.escola_id, carreira=c.nome).count()
    return {'id': str(c.id), 'nome': c.nome, 'aplica_a': c.aplica_a, 'ativo': c.ativo, 'em_uso': em_uso}


def _deficiencia(d):
    em_uso = Usuario.objects.filter(escola_id=d.escola_id, deficiencia=d.nome).count() + \
        Professor.objects.filter(escola_id=d.escola_id, deficiencia=d.nome).count()
    return {'id': str(d.id), 'nome': d.nome, 'ativo': d.ativo, 'em_uso': em_uso}


class _CatalogoView(APIView):
    permission_classes = [IsAuthenticated, SoDireccaoDaEscola]
    modelo = None

    def _escola(self, request):
        escola = get_tenant_escola(request)
        if escola:
            garantir_catalogos(escola)
        return escola

    def _nome(self, request):
        nome = ' '.join(str(request.data.get('nome') or '').split())
        if len(nome) < 2 or len(nome) > 100:
            return None, 'Indique o nome (2 a 100 caracteres).'
        return nome, None


class CategoriasFuncionaisView(_CatalogoView):
    modelo = CategoriaFuncional

    def get(self, request):
        escola = self._escola(request)
        if not escola:
            return Response({'success': True, 'data': []})
        return Response({'success': True, 'data': [_categoria(c) for c in CategoriaFuncional.objects.filter(escola=escola)]})

    def post(self, request):
        escola = self._escola(request)
        nome, erro = self._nome(request)
        aplica = request.data.get('aplica_a') or 'AMBOS'
        if erro or aplica not in dict(CategoriaFuncional.PUBLICOS):
            return Response({'success': False, 'message': erro or 'Indique a quem se aplica a categoria.'}, status=status.HTTP_400_BAD_REQUEST)
        if CategoriaFuncional.objects.filter(escola=escola, nome__iexact=nome).exists():
            return Response({'success': False, 'message': 'Esta categoria já existe.'}, status=status.HTTP_400_BAD_REQUEST)
        ordem = CategoriaFuncional.objects.filter(escola=escola).count()
        c = CategoriaFuncional.objects.create(escola=escola, nome=nome, aplica_a=aplica, ordem=ordem)
        return Response({'success': True, 'data': _categoria(c)}, status=status.HTTP_201_CREATED)


class CategoriaFuncionalDetalheView(_CatalogoView):
    def patch(self, request, pk):
        escola = self._escola(request)
        c = CategoriaFuncional.objects.filter(id=pk, escola=escola).first() if escola else None
        if not c:
            return Response({'success': False, 'message': 'Categoria não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        if 'aplica_a' in request.data:
            if request.data['aplica_a'] not in dict(CategoriaFuncional.PUBLICOS):
                return Response({'success': False, 'message': 'Público inválido.'}, status=status.HTTP_400_BAD_REQUEST)
            c.aplica_a = request.data['aplica_a']
        if 'ativo' in request.data:
            c.ativo = bool(request.data['ativo'])
        c.save()
        return Response({'success': True, 'data': _categoria(c)})


class TiposDeficienciaView(_CatalogoView):
    def get(self, request):
        escola = self._escola(request)
        if not escola:
            return Response({'success': True, 'data': []})
        return Response({'success': True, 'data': [_deficiencia(d) for d in TipoDeficiencia.objects.filter(escola=escola)]})

    def post(self, request):
        escola = self._escola(request)
        nome, erro = self._nome(request)
        if erro:
            return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
        if TipoDeficiencia.objects.filter(escola=escola, nome__iexact=nome).exists():
            return Response({'success': False, 'message': 'Este tipo de deficiência já existe.'}, status=status.HTTP_400_BAD_REQUEST)
        d = TipoDeficiencia.objects.create(escola=escola, nome=nome, ordem=TipoDeficiencia.objects.filter(escola=escola).count())
        return Response({'success': True, 'data': _deficiencia(d)}, status=status.HTTP_201_CREATED)


class TipoDeficienciaDetalheView(_CatalogoView):
    def patch(self, request, pk):
        escola = self._escola(request)
        d = TipoDeficiencia.objects.filter(id=pk, escola=escola).first() if escola else None
        if not d:
            return Response({'success': False, 'message': 'Tipo de deficiência não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        if 'ativo' in request.data:
            d.ativo = bool(request.data['ativo'])
            d.save(update_fields=['ativo'])
        return Response({'success': True, 'data': _deficiencia(d)})
