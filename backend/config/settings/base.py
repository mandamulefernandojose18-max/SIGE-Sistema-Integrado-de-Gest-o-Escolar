import os
from pathlib import Path
from datetime import timedelta
import sys

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Adicionar BASE_DIR e BASE_DIR/apps ao sys.path
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(BASE_DIR / 'apps'))

from dotenv import load_dotenv
load_dotenv(BASE_DIR.parent / '.env')
load_dotenv(BASE_DIR / '.env')

DEBUG = os.environ.get('DEBUG', 'False').lower() in ('true', '1', 't')

# A chave só tem valor de recurso em desenvolvimento/testes; em produção é obrigatória.
_DEV_CONTEXT = (
    DEBUG
    or os.environ.get('DJANGO_SETTINGS_MODULE', '').endswith(('development', 'test'))
    or 'pytest' in sys.modules
)
SECRET_KEY = os.environ.get('SECRET_KEY') or ('dev-only-insecure-key' if _DEV_CONTEXT else '')
if not SECRET_KEY:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured('A variável de ambiente SECRET_KEY é obrigatória fora de desenvolvimento.')

sys_host = os.environ.get('SYSTEM_HOSTNAME', '').strip()
extra_hosts = [sys_host] if sys_host else []

ALLOWED_HOSTS = sorted(set(
    [host.strip() for host in os.environ.get('ALLOWED_HOSTS', '').split(',') if host.strip() and host.strip() != '*']
    + extra_hosts
    + ['sigeima.duckdns.org', 'sigesaas.duckdns.org', 'localhost', '127.0.0.1']
))
CSRF_TRUSTED_ORIGINS = [
    'https://sigeima.duckdns.org',
    'https://sigesaas.duckdns.org',
    'http://localhost:5173',
    'http://127.0.0.1:5173',
]
APPEND_SLASH = False


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Terceiros
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'drf_spectacular',

    # Apps locais do SIGEIMA
    'apps.accounts',
    'apps.tenants',
    'apps.alunos',
    'apps.professores',
    'apps.turmas',
    'apps.disciplinas',
    'apps.notas',
    'apps.pautas',
    'apps.material_escolar',
    'apps.documentos',
    'apps.pagamentos',
    'apps.certificados',
    'apps.dashboard',
    'apps.ferramentas',
    'apps.escudo',
    'apps.atribuicoes',
    'apps.pedagogico',
    'apps.crm',
    'apps.assistente',
    'apps.site_publico',
    'apps.lixeira',
    'apps.percurso',
    'apps.planos',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'common.middleware.sanitizar_entrada.SanitizarEntradaMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'common.middleware.tenant.TenantMiddleware',
    'common.permissions.portal.BarreiraPerfisMiddleware',
    'common.permissions.primeiro_acesso.PrimeiroAcessoMiddleware',
    'apps.alunos.historico.AutorDoPedidoMiddleware',
    'apps.tenants.saas_middleware.VerificarAssinaturaMiddleware',
    'apps.tenants.saas_middleware.VerificarFuncionalidadeMiddleware',
    'apps.certificados.middleware.CarimboDownloadsMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

AUTH_USER_MODEL = 'accounts.Usuario'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Troca obrigatória da senha inicial (data de nascimento / telefone): a API recusa tudo, excepto a troca da senha,
# a quem ainda não a trocou. Ligado por omissão (o painel abre a janela de troca, que não se pode cancelar);
# para desligar numa emergência, EXIGIR_TROCA_PRIMEIRO_ACESSO=False no ambiente. Ver common/permissions/primeiro_acesso.py.
EXIGIR_TROCA_PRIMEIRO_ACESSO = os.environ.get('EXIGIR_TROCA_PRIMEIRO_ACESSO', 'True').lower() in ('true', '1', 't')

# Chave que cifra a cópia da senha inicial aleatória (Usuario.senha_inicial_cifrada). Vazia = deriva da SECRET_KEY.
# Se mudar, as senhas iniciais por entregar deixam de se ler e repõem-se em «Gerir Senha».
SENHA_INICIAL_CHAVE = os.environ.get('SENHA_INICIAL_CHAVE', '')

# Internacionalização e Fuso Horário de Moçambique
LANGUAGE_CODE = 'pt-pt'
TIME_ZONE = 'Africa/Maputo'
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ),
    'DEFAULT_PAGINATION_CLASS': 'common.pagination.StandardResultsSetPagination',
    'PAGE_SIZE': 50,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'EXCEPTION_HANDLER': 'common.exceptions.handler.custom_exception_handler',
    # Limites por escopo; só se aplicam às views que declaram `throttle_scope`.
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.ScopedRateThrottle',
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    # Atrás do Nginx (1 proxy): o IP do cliente é o último valor de X-Forwarded-For, que o Nginx
    # sobrescreve com $remote_addr. Sem isto, os limites de login/verificação seriam contornáveis.
    'NUM_PROXIES': int(os.environ.get('NUM_PROXIES', '1')),
    'DEFAULT_THROTTLE_RATES': {
        'login': os.environ.get('THROTTLE_LOGIN', '10/min'),
        'verificacao': os.environ.get('THROTTLE_VERIFICACAO', '30/min'),
        'contacto': os.environ.get('THROTTLE_CONTACTO', '5/hour'),
        # Auto-inscrição pública: folgado para uma sala de informática (uma só origem), apertado para um robô.
        'inscricao': os.environ.get('THROTTLE_INSCRICAO', '20/hour'),
        # Limites gerais anti-abuso (DDoS aplicacional): por IP (anónimos) e por utilizador autenticado.
        'anon': os.environ.get('THROTTLE_ANON', '120/min'),
        'user': os.environ.get('THROTTLE_USER', '1500/min'),
    },
}

# Contactos oficiais mostrados no site público (página /contacto). Definidos por variáveis de ambiente; vazios = "a configurar".
SITE_CONTACTO = {
    'email': os.environ.get('SITE_CONTACTO_EMAIL', ''),
    'telefone': os.environ.get('SITE_CONTACTO_TELEFONE', ''),
    'endereco': os.environ.get('SITE_CONTACTO_ENDERECO', ''),
}

# SimpleJWT Settings
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.environ.get('JWT_ACCESS_LIFETIME_MINUTES', '30'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.environ.get('JWT_REFRESH_LIFETIME_DAYS', '7'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'SIGNING_KEY': os.environ.get('JWT_SECRET_KEY', SECRET_KEY),
}

# CORS Configuration
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = [
    origin.strip() for origin in os.environ.get(
        'CORS_ALLOWED_ORIGINS',
        'https://sigeima.duckdns.org,https://sigesaas.duckdns.org,http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://localhost:80'
    ).split(',') if origin.strip()
]
CORS_ALLOW_HEADERS = [
    'accept',
    'accept-encoding',
    'authorization',
    'content-type',
    'dnt',
    'origin',
    'user-agent',
    'x-csrftoken',
    'x-requested-with',
    'x-tenant-id',
]
CORS_EXPOSE_HEADERS = [
    'content-disposition',
    'content-type',
]

# OpenAPI / Swagger Documentation
SPECTACULAR_SETTINGS = {
    'TITLE': 'SIGEIMA API — Sistema Informático de Gestão Escolar Integrada e Monitoria Académica',
    'DESCRIPTION': 'API RESTful corporativa SaaS Multi-Tenant conforme as normas do MEC.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

# Interface Swagger/Redoc: só em desenvolvimento por omissão. Em produção o esquema OpenAPI
# (/api/schema/) exige JWT de SUPERADMIN e as páginas /api/docs/ e /api/redoc/ ficam desligadas
# (ligue com API_DOCS_UI=True se precisar).
API_DOCS_UI = os.environ.get('API_DOCS_UI', 'False').lower() in ('true', '1', 't')

# Comprimento mínimo de palavras-passe ESCOLHIDAS pelo utilizador (o código oficial inicial não conta).
MIN_SENHA_UTILIZADOR = 8

# Limites de Upload de Documentos, Materiais Escolares (Base64 / PDF / DOCX) e Logótipos (100 MB)
DATA_UPLOAD_MAX_MEMORY_SIZE = 104857600
FILE_UPLOAD_MAX_MEMORY_SIZE = 104857600
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10000

# Endurecimento de cookies e cabeçalhos (XSS / CSRF / fuga de referer)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'SAMEORIGIN'

# E-mail (avisos do Escudo Anti-IA): so liga se EMAIL_HOST estiver definido no servidor (scripts/definir-email.ps1)
EMAIL_HOST = os.environ.get('EMAIL_HOST', '').strip()
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST else 'django.core.mail.backends.console.EmailBackend'
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 't')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL') or EMAIL_HOST_USER or 'SIGEIMA <nao-responder@sigeima.duckdns.org>'
