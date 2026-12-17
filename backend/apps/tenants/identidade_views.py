"""API de Definições & Logótipo: imagens da própria instituição e os documentos onde cada uma sai."""
from urllib.parse import quote

from django.db import transaction
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions.perfis import SoDireccao
from common.permissions.rbac import IsEscolaAdmin
from common.utils.tenant import get_tenant_escola

from . import identidade_visual as iv
from .models import Escola


class ImportarImagemSerializer(serializers.Serializer):
    nome = serializers.CharField(required=False, max_length=80)
    dados = serializers.CharField(help_text='data:image/png|jpeg|webp;base64 (máx. 2 MB)')


class UsoImagemSerializer(serializers.Serializer):
    nome = serializers.CharField(required=False, max_length=80)
    cabecalho = serializers.JSONField(required=False, help_text="'todos', lista de documentos ou null")
    marca_dagua = serializers.JSONField(required=False, help_text="'todos', lista de documentos ou null")
    sistema = serializers.BooleanField(required=False, help_text='true: marca de água do sistema (fundo dos ecrãs); '
                                                                 'false: retira-a, se for esta imagem a usada')


class UsoDocumentoSerializer(serializers.Serializer):
    documento = serializers.CharField(help_text="chave do documento ou 'sistema' (marca de água dos ecrãs)")
    papel = serializers.ChoiceField(choices=iv.PAPEIS)
    imagem = serializers.CharField(help_text="id da imagem, 'emblema', 'nenhum' ou (só 'sistema') 'predefinido'")


class MolduraDocumentosSerializer(serializers.Serializer):
    documentos = serializers.DictField(child=serializers.BooleanField(),
                                       help_text='{documento: true|false}: leva ou não a moldura «Losangos»')


class _Base(APIView):
    permission_classes = [IsAuthenticated, IsEscolaAdmin, SoDireccao]

    def _executar(self, request, accao=None, mensagem='', codigo=status.HTTP_200_OK):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            with transaction.atomic():
                if accao:
                    escola = Escola.objects.select_for_update().get(pk=escola.pk)
                    accao(escola)
        except iv.IdentidadeInvalida as e:
            return Response({'success': False, 'message': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'success': True, 'message': mensagem, 'data': iv.resumo(escola)}, status=codigo)


class IdentidadeVisualView(_Base):
    @extend_schema(responses=OpenApiTypes.OBJECT, summary='Imagens e usos da própria instituição')
    def get(self, request):
        return self._executar(request)

    @extend_schema(request=ImportarImagemSerializer, responses=OpenApiTypes.OBJECT, summary='Importar logótipo/emblema')
    def post(self, request):
        return self._executar(request, lambda e: iv.adicionar(e, request.data.get('nome'), request.data.get('dados')),
                              'Imagem importada.', status.HTTP_201_CREATED)


    @extend_schema(request=UsoDocumentoSerializer, responses=OpenApiTypes.OBJECT, summary='Mudar um só documento')
    def put(self, request):
        d = request.data
        return self._executar(request, lambda e: iv.definir_documento(e, d.get('documento'), d.get('papel'), d.get('imagem')),
                              'Definições guardadas.')


class IdentidadeMolduraView(_Base):
    @extend_schema(request=MolduraDocumentosSerializer, responses=OpenApiTypes.OBJECT,
                   summary='Escolher os documentos que levam a moldura da página')
    def put(self, request):
        escolhas = request.data.get('documentos')
        # BooleanField aceitaria «sim»/«1»; aqui só valem true e false de verdade (o JSON já os distingue)
        return self._executar(request, lambda e: iv.definir_molduras(e, escolhas), 'Definições guardadas.')


class CorTituloSerializer(serializers.Serializer):
    documentos = serializers.DictField(child=serializers.CharField(allow_null=True),
                                       help_text="{documento: '#RRGGBB' | null}: cor da barra de título; null repõe a de origem")


class IdentidadeCorTituloView(_Base):
    @extend_schema(request=CorTituloSerializer, responses=OpenApiTypes.OBJECT,
                   summary='Escolher a cor da barra de título de cada documento')
    def put(self, request):
        escolhas = request.data.get('documentos')
        return self._executar(request, lambda e: iv.definir_cores_titulo(e, escolhas), 'Definições guardadas.')


class IdentidadePreviaView(_Base):
    @extend_schema(parameters=[OpenApiParameter('documento', str, required=True, enum=list(iv.CHAVES))],
                   responses={(200, 'application/pdf'): OpenApiTypes.BINARY},
                   summary='Amostra em PDF do cabeçalho e da marca de água de um documento')
    def get(self, request):
        from apps.documentos.services.pdf_service import gerar_amostra_identidade_pdf
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)
        tipo = request.query_params.get('documento')
        rotulo = next((r for chave, r, _ in iv.DOCUMENTOS if chave == tipo), None)
        if not rotulo:
            return Response({'success': False, 'message': 'Documento desconhecido.'}, status=status.HTTP_400_BAD_REQUEST)
        resposta = HttpResponse(gerar_amostra_identidade_pdf(escola, tipo, rotulo), content_type='application/pdf')
        resposta['Content-Disposition'] = (f'attachment; filename="Amostra - {tipo}.pdf"; '
                                           f"filename*=UTF-8''{quote(f'Amostra - {rotulo}.pdf')}")
        return resposta


class IdentidadeImagemView(_Base):
    @extend_schema(request=UsoImagemSerializer, responses=OpenApiTypes.OBJECT, summary='Definir onde a imagem sai')
    def put(self, request, pk):
        def accao(escola):
            if 'nome' in request.data:
                iv.renomear(escola, pk, request.data.get('nome'))
            for papel in iv.PAPEIS:
                if papel in request.data:
                    iv.definir_uso(escola, pk, papel, request.data.get(papel))
            if 'sistema' in request.data:
                sistema = request.data.get('sistema')
                if not isinstance(sistema, bool):
                    raise iv.IdentidadeInvalida('Indique Sim ou Não para a marca de água do sistema.')
                iv.definir_sistema(escola, pk, sistema)
        return self._executar(request, accao, 'Definições guardadas.')

    @extend_schema(responses=OpenApiTypes.OBJECT, summary='Eliminar imagem')
    def delete(self, request, pk):
        return self._executar(request, lambda e: iv.eliminar(e, pk), 'Imagem eliminada.')
