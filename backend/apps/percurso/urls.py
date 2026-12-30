from django.urls import path

from . import plano_views, views

urlpatterns = [
    path('plano-alunos/', plano_views.PlanoAlunosView.as_view(), name='plano_alunos'),
    path('plano-alunos/calcular/', plano_views.PlanoCalcularView.as_view(), name='plano_alunos_calcular'),
    path('plano-alunos/aprovar/', plano_views.PlanoAprovarView.as_view(), name='plano_alunos_aprovar'),
    path('plano-alunos/exportar/', plano_views.PlanoExportarView.as_view(), name='plano_alunos_exportar'),
    path('config/', views.ConfigView.as_view(), name='percurso_config'),
    path('historico/', views.AlunoCodigoView.as_view(), name='percurso_historico'),
    path('pendentes/', views.PendentesView.as_view(), name='percurso_pendentes'),
    path('vagas/', views.VagasView.as_view(), name='percurso_vagas'),
    path('alunos/<uuid:aluno_id>/registos/', views.RegistosView.as_view(), name='percurso_registos'),
    path('alunos/<uuid:aluno_id>/renovar/', views.RenovarView.as_view(), name='percurso_renovar'),
    path('alunos/<uuid:aluno_id>/resultado/', views.ResultadoView.as_view(), name='percurso_resultado'),
    path('registos/<uuid:pk>/anular/', views.RegistoAnularView.as_view(), name='percurso_registo_anular'),
    path('matriculas/<uuid:pk>/turma/', views.ColocarView.as_view(), name='percurso_colocar'),
]
