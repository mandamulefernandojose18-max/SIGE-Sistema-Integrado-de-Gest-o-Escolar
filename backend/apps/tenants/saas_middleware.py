import time
from django.utils.deprecation import MiddlewareMixin
from django.http import JsonResponse
from rest_framework_simplejwt.authentication import JWTAuthentication

# Cache leve em memória com expiração (TTL de 45 segundos)
_ASSINATURA_CACHE = {}
_CACHE_TTL = 45


def obter_estado_assinatura_cached(instituicao_id):
    agora = time.time()
    cached = _ASSINATURA_CACHE.get(str(instituicao_id))
    if cached and (agora - cached['timestamp']) < _CACHE_TTL:
        return cached['estado'], cached['assinatura_id']

    from apps.tenants.models import SaasAssinatura
    ass = SaasAssinatura.objects.filter(instituicao_id=instituicao_id).select_related('plano').order_by('-created_at').first()
    if ass:
        from apps.tenants.saas_services import avaliar_expiracao_assinatura
        estado = avaliar_expiracao_assinatura(ass)
        ass_id = ass.id
    else:
        # Se ainda não possui registo SaaS, consideramos activa (retrocompatibilidade)
        estado = 'activa'
        ass_id = None

    _ASSINATURA_CACHE[str(instituicao_id)] = {
        'estado': estado,
        'assinatura_id': ass_id,
        'timestamp': agora
    }
    return estado, ass_id


def suspensao_em_modo_leitura(escola):
    """
    Suspensão por falta de pagamento (assinatura 'suspensa', escola SUSPENSA, sem bloqueio manual):
    a escola entra em modo de apenas leitura em vez de ficar totalmente bloqueada.
    Desactivação manual do SuperAdmin e bloqueio manual continuam a bloquear tudo.
    """
    if escola is None or getattr(escola, 'bloqueada_manualmente', False):
        return False
    if str(getattr(escola, 'status', '') or '').strip().upper() != 'SUSPENSA':
        return False
    estado, _ = obter_estado_assinatura_cached(escola.id)
    return estado == 'suspensa'


def limpar_cache_assinatura(instituicao_id=None):
    if instituicao_id:
        _ASSINATURA_CACHE.pop(str(instituicao_id), None)
    else:
        _ASSINATURA_CACHE.clear()


class VerificarFuncionalidadeMiddleware(MiddlewareMixin):
    """
    Bloqueia (403) rotas de funcionalidades que não fazem parte do pacote da escola.
    - SUPERADMIN: isento. Escola sem pacote: acesso total. Núcleo MEC: nunca bloqueado.
    """

    def process_request(self, request):
        from apps.tenants.pacotes import (
            PERMISSAO_POR_PERFIL, ROTAS_LIVRES_PERFIL, funcionalidade_para_caminho, funcionalidades_da_escola,
        )
        user = getattr(request, 'user', None)
        if not (user and user.is_authenticated) or getattr(user, 'role', '') == 'SUPERADMIN':
            return None
        chave = funcionalidade_para_caminho(request.path)
        # Painel do perfil: sem a permissão do painel no plano, o perfil só pode iniciar/terminar sessão.
        painel = PERMISSAO_POR_PERFIL.get(getattr(user, 'role', ''))
        if painel and request.path.startswith('/api/') and not request.path.startswith(ROTAS_LIVRES_PERFIL):
            escola_p = getattr(request, 'tenant', None) or getattr(user, 'escola', None)
            incl_p = funcionalidades_da_escola(escola_p)
            if incl_p is not None and painel not in incl_p:
                return JsonResponse({
                    'success': False,
                    'codigo': 'PAINEL_NAO_INCLUIDO',
                    'funcionalidade': painel,
                    'message': 'O plano contratado pela sua instituição não inclui este painel. Contacte a Direcção da escola.',
                }, status=403)
        if not chave:
            return None
        escola = getattr(request, 'tenant', None) or getattr(user, 'escola', None)
        incluidas = funcionalidades_da_escola(escola)
        if incluidas is None or chave in incluidas:
            return None
        return JsonResponse({
            'success': False,
            'codigo': 'FUNCIONALIDADE_NAO_INCLUIDA',
            'funcionalidade': chave,
            'message': 'Esta funcionalidade não está incluída no pacote contratado pela sua instituição. '
                       'Contacte o Engenheiro do Sistema para mudar de pacote.',
        }, status=403)


class VerificarAssinaturaMiddleware(MiddlewareMixin):
    """
    Middleware corporativo de Controlo de Acesso por Assinatura SaaS:
    - SUPERADMIN: Totalmente isento (acesso irrestrito e soberano).
    - teste / activa / fatura_pendente: Acesso total.
    - em_atraso: Acesso total + cabeçalho de aviso X-Assinatura-Alerta: em_atraso.
    - restrita: Leitura permitida (GET/HEAD/OPTIONS); mutações bloqueadas (POST/PUT/PATCH/DELETE)
      exceto envio de comprovativos de pagamento.
    - suspensa / cancelada: Apenas login, logout e rotas de regularização/pagamento da assinatura.
    """

    ROTAS_ISENTAS_SEMPRE = (
        '/api/v1/auth/',
        '/api/v1/health',
        '/api/v1/health/',
        '/health',
        '/health/',
        '/api/docs/',
        '/api/schema/',
        '/api/redoc/',
        '/api/v1/certificados/verificar/',
        '/api/v1/saas/minha-assinatura',
        '/api/v1/saas/minha-assinatura/',
        '/api/v1/saas/minha-assinatura/configurar',
        '/api/v1/saas/minha-assinatura/configurar/',
        '/api/v1/saas/coordenadas',
        '/api/v1/saas/coordenadas/',
        '/api/v1/saas/faturas',
        '/api/v1/saas/faturas/',
        '/api/v1/saas/pagamentos',
        '/api/v1/saas/pagamentos/',
        '/api/v1/saas/registar-pagamento',
        '/api/v1/saas/registar-pagamento/',
        '/api/v1/saas/calcular-adiantamento',
        '/api/v1/saas/calcular-adiantamento/',
        '/api/v1/saas/planos-disponiveis',
        '/api/v1/saas/planos-disponiveis/',
    )

    def process_request(self, request):
        # 1. Garante identificação do utilizador via Bearer se ainda não autenticado
        if not (hasattr(request, 'user') and request.user.is_authenticated):
            auth_header = request.headers.get('Authorization') or request.META.get('HTTP_AUTHORIZATION')
            raw_token = None
            if auth_header and auth_header.startswith('Bearer '):
                raw_token = auth_header.split(' ', 1)[1].strip()
            elif request.GET.get('token'):
                raw_token = request.GET.get('token').strip()
            if raw_token:
                try:
                    jwt_auth = JWTAuthentication()
                    validated_token = jwt_auth.get_validated_token(raw_token)
                    request.user = jwt_auth.get_user(validated_token)
                except Exception:
                    pass

        # SuperAdmin é sempre soberano e isento de bloqueios SaaS
        if hasattr(request, 'user') and getattr(request.user, 'role', '') == 'SUPERADMIN':
            return None

        # Verificar tenant associado
        instituicao = getattr(request, 'tenant', None)
        if not instituicao and hasattr(request, 'user') and getattr(request.user, 'escola', None):
            instituicao = request.user.escola

        if not instituicao:
            return None

        estado, assinatura_id = obter_estado_assinatura_cached(instituicao.id)
        request.assinatura_estado = estado
        request.assinatura_id = assinatura_id

        path = request.path

        # 2a. SUSPENSA: modo de apenas leitura (consulta livre; só pagamentos/regularização permitem escrita)
        if estado == 'suspensa':
            is_isenta = any(path.startswith(prefix) for prefix in self.ROTAS_ISENTAS_SEMPRE)
            if request.method not in ('GET', 'HEAD', 'OPTIONS') and not is_isenta:
                return JsonResponse({
                    'success': False,
                    'codigo': 'ASSINATURA_RESTRITA',
                    'estado_assinatura': estado,
                    'message': (
                        f'Subscrição suspensa: a instituição ({instituicao.nome}) está em modo de apenas leitura. '
                        f'Pode consultar os dados, mas não criar, editar ou eliminar até regularizar o pagamento '
                        f'(submeta o comprovativo na página de regularização).'
                    )
                }, status=403)

        # 2b. CANCELADA: bloqueio total (apenas login, logout e regularização)
        elif estado == 'cancelada':
            is_isenta = any(path.startswith(prefix) for prefix in self.ROTAS_ISENTAS_SEMPRE)
            if not is_isenta:
                return JsonResponse({
                    'success': False,
                    'codigo': 'ASSINATURA_SUSPENSA',
                    'estado_assinatura': estado,
                    'message': (
                        f'Acesso suspenso: A sua instituição ({instituicao.nome}) encontra-se com a subscrição {estado.upper()}. '
                        f'O acesso às funcionalidades normais está temporariamente bloqueado até regularização da fatura. '
                        f'Aceda à página de regularização de pagamentos para submeter o comprovativo de liquidação.'
                    )
                }, status=403)

        # 3. Verificação para ESTADO RESTRITA (Somente Leitura)
        elif estado == 'restrita':
            if request.method not in ('GET', 'HEAD', 'OPTIONS'):
                is_rota_pagamento = any(path.startswith(p) for p in (
                    '/api/v1/saas/pagamentos',
                    '/api/v1/saas/registar-pagamento',
                    '/api/v1/auth/logout',
                ))
                if not is_rota_pagamento:
                    return JsonResponse({
                        'success': False,
                        'codigo': 'ASSINATURA_RESTRITA',
                        'estado_assinatura': estado,
                        'message': (
                            f'Acesso em modo restrito (apenas consulta): O prazo de tolerância da subscrição da instituição ({instituicao.nome}) expirou. '
                            f'Não é permitido criar, editar ou eliminar dados até à regularização do pagamento.'
                        )
                    }, status=403)

        return None

    def process_response(self, request, response):
        # Injeta cabeçalho com alerta para o frontend quando em_atraso ou restrita
        estado = getattr(request, 'assinatura_estado', None)
        if estado in ('em_atraso', 'restrita', 'suspensa'):
            response['X-Assinatura-Alerta'] = estado
        return response
