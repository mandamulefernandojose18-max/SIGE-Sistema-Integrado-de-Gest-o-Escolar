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


_EXPIRACAO_CACHE = {}


def aplicar_expiracao_automatica(escola):
    """
    Escola cuja validade terminou passa SOZINHA a EXPIRADA (inactiva), sem esperar que alguém a marque.
    No máximo uma verificação por escola de 45 em 45 segundos. Actualiza também a instância recebida.
    """
    if escola is None or getattr(escola, 'id', None) is None:
        return
    agora = time.time()
    if agora - _EXPIRACAO_CACHE.get(str(escola.id), 0) < _CACHE_TTL:
        return
    _EXPIRACAO_CACHE[str(escola.id)] = agora
    try:
        from apps.tenants.saas_services import expirar_contrato_legado
        expirar_contrato_legado(escola)
        # Com assinatura SaaS, o estado da facturação decide (e fica no log); a escola acompanha-o neste mesmo pedido.
        estado, ass_id = obter_estado_assinatura_cached(escola.id)
        if ass_id and estado in ('restrita', 'suspensa'):
            escola.refresh_from_db(fields=['status'])
    except Exception:
        pass   # a verificação nunca pode deitar abaixo o pedido


def modo_de_leitura_da_escola(escola):
    """
    'expirada' | 'restrita' | 'suspensa' | None. Subscrição expirada = escola inactiva em modo SÓ DE VISUALIZAÇÃO.
    Bloqueio manual do Super Admin, desactivação manual, escola removida e assinatura cancelada continuam a bloquear tudo.
    """
    if escola is None or getattr(escola, 'bloqueada_manualmente', False):
        return None
    st = str(getattr(escola, 'status', '') or '').strip().upper()
    if st in ('ELIMINADA', 'PENDENTE'):
        return None
    estado, ass_id = obter_estado_assinatura_cached(escola.id)
    if estado == 'cancelada':
        return None
    if estado == 'restrita' and st in ('ATIVA', 'EXPIRADA'):
        return 'restrita'
    if estado == 'suspensa' and st in ('ATIVA', 'EXPIRADA', 'SUSPENSA'):
        return 'suspensa'
    if st == 'EXPIRADA':
        return 'expirada'
    return None


def suspensao_em_modo_leitura(escola):
    """True se a escola, mesmo não ATIVA, deve entrar em modo de apenas leitura em vez de ficar totalmente bloqueada
    (subscrição expirada, restrita ou suspensa por falta de pagamento)."""
    return modo_de_leitura_da_escola(escola) is not None


def limpar_cache_assinatura(instituicao_id=None):
    if instituicao_id:
        _ASSINATURA_CACHE.pop(str(instituicao_id), None)
        _EXPIRACAO_CACHE.pop(str(instituicao_id), None)
    else:
        _ASSINATURA_CACHE.clear()
        _EXPIRACAO_CACHE.clear()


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
        # Fica registado (por escola e funcionalidade) para o Super Admin ver onde há procura por outro plano.
        from apps.tenants.plano_info import registar_bloqueio
        registar_bloqueio(escola, chave)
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
        '/api/v1/saas/meu-plano',
        '/api/v1/saas/pedir-mudanca-plano',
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

        is_isenta = any(path.startswith(prefix) for prefix in self.ROTAS_ISENTAS_SEMPRE)
        metodo_seguro = request.method in ('GET', 'HEAD', 'OPTIONS')

        # 2. CANCELADA: bloqueio total (apenas login, logout e regularização)
        if estado == 'cancelada':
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
            return None

        # 3. SUBSCRIÇÃO EXPIRADA (expirada / restrita / suspensa): escola inactiva em modo SÓ DE VISUALIZAÇÃO.
        # Nada de cadastrar, editar, eliminar, importar, exportar, descarregar ou imprimir; só se consulta no ecrã.
        modo = modo_de_leitura_da_escola(instituicao)
        if modo and not is_isenta:
            request.modo_so_visualizacao = True
            if not metodo_seguro:
                # A regularização do pagamento continua possível; em 'suspensa' vale toda a área isenta (já acima).
                if any(path.startswith(p) for p in self.ESCRITA_PERMITIDA_EM_LEITURA):
                    return None
                return JsonResponse({
                    'success': False,
                    'codigo': 'ASSINATURA_RESTRITA',
                    'modo_leitura': True,
                    'estado_assinatura': estado,
                    'message': self._mensagem_escrita(modo, instituicao.nome),
                }, status=403)
            from apps.tenants.pacotes import pedido_de_ficheiro
            if pedido_de_ficheiro(path, request.GET):
                return self._resposta_sem_ficheiros(estado)
        elif modo and not metodo_seguro and modo != 'suspensa':
            # Rotas isentas (pagamentos, etc.): em 'restrita'/'expirada' só as de regularização aceitam escrita.
            if not any(path.startswith(p) for p in self.ESCRITA_PERMITIDA_EM_LEITURA):
                return JsonResponse({
                    'success': False,
                    'codigo': 'ASSINATURA_RESTRITA',
                    'modo_leitura': True,
                    'estado_assinatura': estado,
                    'message': self._mensagem_escrita(modo, instituicao.nome),
                }, status=403)

        return None

    # Em modo só de visualização, a Direcção ainda pode regularizar o pagamento e pedir a mudança de plano.
    ESCRITA_PERMITIDA_EM_LEITURA = (
        '/api/v1/saas/pagamentos',
        '/api/v1/saas/registar-pagamento',
        '/api/v1/saas/pedir-mudanca-plano',
        '/api/v1/auth/logout',
        '/api/v1/auth/refresh',
    )

    @staticmethod
    def _mensagem_escrita(modo, nome):
        if modo == 'suspensa':
            return (f'Subscrição suspensa: a instituição ({nome}) está em modo de apenas leitura. '
                    f'Pode consultar os dados, mas não criar, editar ou eliminar até regularizar o pagamento '
                    f'(submeta o comprovativo na página de regularização).')
        if modo == 'restrita':
            return (f'Acesso em modo restrito (apenas consulta): O prazo de tolerância da subscrição da instituição ({nome}) expirou. '
                    f'Não é permitido criar, editar ou eliminar dados até à regularização do pagamento.')
        return (f'Subscrição expirada: a instituição ({nome}) está inactiva e só pode visualizar os dados. '
                f'Não é permitido cadastrar, editar, eliminar, importar nem exportar até à renovação da subscrição.')

    @staticmethod
    def _resposta_sem_ficheiros(estado):
        return JsonResponse({
            'success': False,
            'codigo': 'SO_VISUALIZACAO',
            'modo_leitura': True,
            'estado_assinatura': estado,
            'message': ('Subscrição expirada: a instituição está inactiva e só pode visualizar os dados no ecrã. '
                        'Não é possível exportar, descarregar, imprimir nem importar até à renovação da subscrição.'),
        }, status=403)

    def process_response(self, request, response):
        # Rede de segurança do «só visualização»: nenhum ficheiro (PDF, Excel, Word, CSV, ZIP...) sai, qualquer que seja a rota.
        if getattr(request, 'modo_so_visualizacao', False):
            from apps.tenants.pacotes import resposta_e_ficheiro
            if response.status_code < 400 and resposta_e_ficheiro(response):
                return self._resposta_sem_ficheiros(getattr(request, 'assinatura_estado', None))
        # Injeta cabeçalho com alerta para o frontend quando em_atraso ou restrita
        estado = getattr(request, 'assinatura_estado', None)
        if estado in ('em_atraso', 'restrita', 'suspensa'):
            response['X-Assinatura-Alerta'] = estado
        elif getattr(request, 'modo_so_visualizacao', False):
            response['X-Assinatura-Alerta'] = 'expirada'
        return response
