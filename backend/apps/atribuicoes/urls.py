from django.urls import path

from .views import AtribuicoesView, AtribuicaoDetalheView, SugestoesView, ModeloDetalheView, MeusCargosView

urlpatterns = [
    path('meus-cargos', MeusCargosView.as_view()),
    path('meus-cargos/', MeusCargosView.as_view()),
    path('sugestoes', SugestoesView.as_view()),
    path('sugestoes/', SugestoesView.as_view()),
    path('modelos/<uuid:pk>', ModeloDetalheView.as_view()),
    path('modelos/<uuid:pk>/', ModeloDetalheView.as_view()),
    path('<uuid:pk>', AtribuicaoDetalheView.as_view()),
    path('<uuid:pk>/', AtribuicaoDetalheView.as_view()),
    path('', AtribuicoesView.as_view()),
]
