from django.urls import re_path

from .views_identificacao import (
    DocumentoIdentificacaoView, DocumentosIdentificacaoView, ExportarIdentificacaoView, MinhaFotoView, ValidarFotoView,
)

urlpatterns = [
    re_path(r'^$', DocumentosIdentificacaoView.as_view(), name='documentos_identificacao'),
    re_path(r'^exportar/?$', ExportarIdentificacaoView.as_view(), name='documentos_identificacao_exportar'),
    re_path(r'^validar-foto/?$', ValidarFotoView.as_view(), name='documentos_identificacao_validar_foto'),
    re_path(r'^minha-foto/?$', MinhaFotoView.as_view(), name='documentos_identificacao_minha_foto'),
    re_path(r'^(?P<pk>[0-9a-f-]{36})/?$', DocumentoIdentificacaoView.as_view(), name='documentos_identificacao_detalhe'),
]
