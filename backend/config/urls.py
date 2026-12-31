from django.conf import settings
from django.contrib import admin
from rest_framework.permissions import IsAuthenticated
from common.permissions.rbac import IsSuperAdmin
from django.urls import path, re_path, include
from django.http import JsonResponse
from apps.ferramentas.views import pagina_ia_prova
from apps.escudo.urls import publico as escudo_publico
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

def _versao_do_sistema():
    """Versão e build reais. Na VM o deploy copia frontend/version.json para backend/versao_build.json (o contentor só
    monta a pasta backend); em desenvolvimento lê directamente frontend/version.json."""
    import json
    from pathlib import Path
    backend = Path(__file__).resolve().parents[1]
    for caminho in (backend / 'versao_build.json', backend.parent / 'frontend' / 'version.json'):
        try:
            with open(caminho, encoding='utf-8-sig') as f:
                d = json.load(f)
            return str(d.get('version') or 'desconhecida'), str(d.get('build') or 'desconhecido')
        except (OSError, ValueError):
            continue
    return 'desconhecida', 'desconhecido'


def health_check(request):
    versao, build = _versao_do_sistema()
    return JsonResponse({
        'status': 'ok',
        'service': 'SIGEIMA — Sistema Informático de Gestão Escolar Integrada e Monitoria Académica (Django REST Framework SaaS)',
        'version': versao,
        'build': build
    })

api_v1_patterns = [
    re_path(r'^health/?', health_check, name='api_v1_health'),
    re_path(r'^auth/?', include('apps.accounts.urls')),
    re_path(r'^escola-admin/turmas/?', include('apps.turmas.urls')),
    re_path(r'^turmas/?', include('apps.turmas.urls')),
    re_path(r'^alunos/?', include('apps.alunos.urls')),
    re_path(r'^professores/?', include('apps.professores.urls')),
    re_path(r'^plano-curricular/', include('apps.disciplinas.plano_urls')),
    re_path(r'^disciplinas/?', include('apps.disciplinas.urls')),
    re_path(r'^notas/?', include('apps.notas.urls')),
    re_path(r'^pautas/?', include('apps.pautas.urls')),
    re_path(r'^material-escolar/?', include('apps.material_escolar.urls')),
    re_path(r'^pagamentos/?', include('apps.pagamentos.urls')),
    re_path(r'^certificados/?', include('apps.certificados.urls')),
    re_path(r'^documentos-identificacao/', include('apps.documentos.urls_identificacao')),
    re_path(r'^impressao/?', include('apps.documentos.urls')),
    re_path(r'^documentos/?', include('apps.documentos.urls')),
    re_path(r'^dashboard/?', include('apps.dashboard.urls')),
    path('material-portais/', include('apps.documentos.urls_material')),
    re_path(r'^ferramentas/?', include('apps.ferramentas.urls')),
    re_path(r'^escudo/', include('apps.escudo.urls')),
    re_path(r'^atribuicoes/', include('apps.atribuicoes.urls')),
    re_path(r'^pedagogico/', include('apps.pedagogico.urls')),
    re_path(r'^crm/', include('apps.crm.urls')),
    re_path(r'^assistente/', include('apps.assistente.urls')),
    re_path(r'^site/', include('apps.site_publico.urls')),
    re_path(r'^public/', include('apps.alunos.urls_publico')),
    re_path(r'^lixeira/', include('apps.lixeira.urls')),
    re_path(r'^percurso/', include('apps.percurso.urls')),
    re_path(r'^planos-aula/', include('apps.planos.urls')),
    re_path(r'^planos-docente/', include('apps.planos.urls_docente')),
    path('', include('apps.tenants.urls')),
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('health', health_check, name='health_no_slash'),
    path('health/', health_check, name='health'),

    # Rotas diretas de Ferramentas /ferramentas/prompt-gateway
    re_path(r'^ferramentas/?', include('apps.ferramentas.urls')),

    # Escudo Anti-IA: destino dos QR e códigos de barras de cada cópia (/ia/v/<prova>/<cópia>/...)
    *escudo_publico,

    # Página pública com as instruções para IA, aberta pelo QR Code das provas codificadas
    path('ia/', pagina_ia_prova, name='pagina_ia_geral'),
    path('ia/<str:codigo>/', pagina_ia_prova, name='pagina_ia_prova'),

    # API Versionada /api/v1/
    re_path(r'^api/v1/?', include(api_v1_patterns)),

    # OpenAPI Schema: só SUPERADMIN autenticado (JWT). Não expõe publicamente o mapa completo da API.
    path('api/schema/', SpectacularAPIView.as_view(permission_classes=[IsAuthenticated, IsSuperAdmin]), name='schema'),
]

# Swagger UI / Redoc: desligados em produção por omissão (API_DOCS_UI=True para activar).
if getattr(settings, 'API_DOCS_UI', False):
    urlpatterns += [
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
        path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    ]

