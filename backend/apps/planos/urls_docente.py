from django.urls import path, re_path

from . import docente, pagamentos_docente as pag

urlpatterns = [
    path('assinatura/', pag.MinhaAssinaturaView.as_view(), name='docente_assinatura'),
    path('pacotes/', pag.PacotesView.as_view(), name='docentes_pacotes'),
    path('instrucoes/', pag.InstrucoesView.as_view(), name='docentes_instrucoes'),
    path('pagamentos/', pag.PagamentosView.as_view(), name='docentes_pagamentos'),
    path('pagamentos/<uuid:pk>/comprovativo/', pag.ComprovativoView.as_view(), name='docentes_comprovativo'),
    re_path(r'^pagamentos/(?P<pk>[0-9a-f-]{36})/(?P<decisao>confirmar|rejeitar)/$',
            pag.DecidirPagamentoView.as_view(), name='docentes_decidir'),
    path('catalogo/', docente.CatalogoView.as_view(), name='docentes_catalogo'),
    path('docentes/', docente.DocentesView.as_view(), name='docentes_planos'),
    path('docentes/<uuid:pk>/', docente.DocenteView.as_view(), name='docente_planos'),
    path('docentes/<uuid:pk>/nova-senha/', docente.NovaSenhaView.as_view(), name='docente_planos_senha'),
    path('opcoes/', docente.OpcoesView.as_view(), name='docente_opcoes'),
    path('planos/', docente.PlanosView.as_view(), name='docente_planos_aula'),
    path('planos/<uuid:pk>/', docente.PlanoView.as_view(), name='docente_plano_aula'),
    re_path(r'^planos/(?P<pk>[0-9a-f-]{36})/(?P<formato>docx|pdf)/$',
            docente.DescarregarView.as_view(), name='docente_plano_descarregar'),
]
