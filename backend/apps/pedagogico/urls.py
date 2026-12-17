from django.urls import path

from . import views

urlpatterns = [
    path('regras/', views.RegrasView.as_view(), name='pedagogico_regras'),
    path('coordenadores/', views.CoordenadoresView.as_view(), name='pedagogico_coordenadores'),
    path('coordenadores/exportar/', views.ExportarCoordenadoresView.as_view(), name='pedagogico_coordenadores_exportar'),
    path('coordenadores/director-classe/', views.NomearDirectorClasseView.as_view(), name='pedagogico_nomear_dc'),
    path('coordenadores/director-turma/', views.NomearDirectorTurmaView.as_view(), name='pedagogico_nomear_dt'),
    path('coordenadores/delegado/', views.DelegadoView.as_view(), name='pedagogico_delegado'),
    path('meus-cargos/', views.MeusCargosView.as_view(), name='pedagogico_meus_cargos'),
    path('estatisticas/professor/', views.EstatisticaProfessorView.as_view(), name='pedagogico_estat_professor'),
    path('estatisticas/classe/', views.EstatisticaClasseView.as_view(), name='pedagogico_estat_classe'),
    path('estatisticas/delegado/', views.EstatisticaDelegadoView.as_view(), name='pedagogico_estat_delegado'),
    path('homologacao/', views.HomologacaoView.as_view(), name='pedagogico_homologacao'),
    path('homologacao/decididos/', views.HomologacaoDecididosView.as_view(), name='pedagogico_homologacao_decididos'),
    path('homologacao/decididos/vistas/', views.HomologacaoVistasView.as_view(), name='pedagogico_homologacao_vistas'),
    path('homologacao/director-classe/',views.HomologarDirectorClasseView.as_view()),
    path('homologacao/director-turma/', views.HomologarDirectorTurmaView.as_view()),
    path('homologacao/delegado/', views.HomologarDelegadoView.as_view()),
    path('homologacao/horarios/', views.HomologarHorariosView.as_view()),
    path('homologacao/calendario/', views.HomologarCalendarioView.as_view()),
]
