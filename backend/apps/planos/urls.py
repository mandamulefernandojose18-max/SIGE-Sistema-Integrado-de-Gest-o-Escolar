from django.urls import path, re_path

from . import views

urlpatterns = [
    path('', views.PlanosView.as_view(), name='planos_aula'),
    path('opcoes/', views.OpcoesView.as_view(), name='planos_opcoes'),
    path('catalogo/', views.CatalogoView.as_view(), name='planos_catalogo'),
    path('catalogo/<uuid:pk>/', views.CatalogoView.as_view(), name='planos_catalogo_item'),
    path('<uuid:pk>/', views.PlanoView.as_view(), name='plano_aula'),
    path('<uuid:pk>/rascunho-ia/', views.RascunhoIAView.as_view(), name='plano_aula_ia'),
    path('<uuid:pk>/emitir/', views.EmitirView.as_view(), name='plano_aula_emitir'),
    re_path(r'^(?P<pk>[0-9a-f-]{36})/versoes/(?P<numero>\d+)/(?P<formato>docx|pdf)/$',
            views.DescarregarView.as_view(), name='plano_aula_descarregar'),
]
