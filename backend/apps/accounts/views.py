from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenRefreshView
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from .models import Usuario, LogAcesso
from .serializers import UsuarioSerializer, LoginSerializer, RedefinirSenhaSerializer
from . import bloqueio_login
from common.permissions.rbac import IsDirectorEscola, IsEscolaAdmin

# Limite da troca da própria senha (utilizador já autenticado). Usa a cache do Django.
# O bloqueio da ENTRADA (3 falhas → 2 h) está em bloqueio_login.py, na base de dados.
LOGIN_MAX_FALHAS = 5
LOGIN_JANELA_SEGUNDOS = 15 * 60


def _incrementar_falhas(chave):
    if cache.add(chave, 1, LOGIN_JANELA_SEGUNDOS):
        return 1
    try:
        return cache.incr(chave)
    except ValueError:
        cache.set(chave, 1, LOGIN_JANELA_SEGUNDOS)
        return 1


def _e_senha_inicial(user, senha) -> bool:
    """True se a «nova» senha é a própria senha inicial (então a conta continua em 1.º acesso)."""
    from common.utils.senha_inicial import confere_senha_inicial
    return confere_senha_inicial(user, senha)


def _ip_cliente(request):
    return request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR', '127.0.0.1')


def _chaves_login(request):
    ident = (request.data.get('email') or request.data.get('usuario') or request.data.get('username')
             or request.data.get('codigo') or '')
    return bloqueio_login.chaves(ident, _ip_cliente(request))


def _registar_falha_login(chave_ip, chave_global):
    """Conta uma falha nas duas chaves. Devolve (falhas desta origem, fim do bloqueio ou None)."""
    falhas, fim_ip = bloqueio_login.registar_falha(chave_ip, bloqueio_login.MAX_FALHAS)
    _, fim_global = bloqueio_login.registar_falha(chave_global, bloqueio_login.MAX_FALHAS_GLOBAL)
    fins = [f for f in (fim_ip, fim_global) if f]
    return falhas, (max(fins) if fins else None)


def _resposta_bloqueio(fim):
    from django.utils import timezone
    restante = max(1, int((fim - timezone.now()).total_seconds()))
    minutos = -(-restante // 60)
    hora = timezone.localtime(fim).strftime('%H:%M')
    msg = (f'Conta bloqueada por {bloqueio_login.MAX_FALHAS} tentativas falhadas. '
           f'Por segurança, só poderá voltar a entrar às {hora} (dentro de {minutos} minuto{"s" if minutos != 1 else ""}).')
    return Response({'success': False, 'bloqueado': True, 'message': msg, 'detail': msg,
                     'bloqueado_ate': fim.isoformat(), 'segundos_restantes': restante},
                    status=status.HTTP_429_TOO_MANY_REQUESTS, headers={'Retry-After': str(restante)})


def _registar_bloqueio(request, user=None):
    try:
        LogAcesso.objects.create(
            escola=getattr(user, 'escola', None), usuario=user,
            ip=_ip_cliente(request),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            tipo='LOGIN_BLOQUEADO'
        )
    except Exception:
        pass


class LogoutView(APIView):
    """Termina a sessão: coloca o refresh token na blacklist (deixa de poder gerar novos acessos).

    Aceita o refresh token no corpo; responde sempre 200 (idempotente, sem revelar se o token era válido)."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        refresh = (request.data.get('refresh') or request.data.get('refreshToken') or '').strip()
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except TokenError:
                pass
        return Response({'success': True, 'message': 'Sessão terminada.'})


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'login'

    def post(self, request):
        chave_ip, chave_global = _chaves_login(request)
        fim = bloqueio_login.bloqueado_ate(chave_ip, chave_global)
        if fim:
            return _resposta_bloqueio(fim)

        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            msg = 'Credenciais invalidas.'
            if isinstance(errors, dict):
                first_val = next(iter(errors.values()), None)
                if isinstance(first_val, list) and len(first_val) > 0:
                    msg = str(first_val[0])
                elif isinstance(first_val, str):
                    msg = first_val
            elif isinstance(errors, list) and len(errors) > 0:
                msg = str(errors[0])
            extra = {}
            if chave_ip and msg.lower().startswith('credenciais'):
                falhas, fim = _registar_falha_login(chave_ip, chave_global)
                if fim:
                    _registar_bloqueio(request)
                    return _resposta_bloqueio(fim)
                extra['tentativas_restantes'] = max(0, bloqueio_login.MAX_FALHAS - falhas)
            return Response({
                'success': False,
                'message': msg,
                'detail': msg,
                **extra,
            }, status=status.HTTP_401_UNAUTHORIZED)

        data = serializer.validated_data
        user = data['user']

        # Segundo factor (TOTP): só depois de a palavra-passe estar correcta e antes de emitir qualquer token.
        if getattr(user, 'totp_ativo', False):
            from .views_2fa import verificar_segundo_factor
            falhas_2fa = {}

            def _falha_2fa(_chave):
                # Chamado pelo 2FA uma vez por chave; contamos as duas de uma só vez.
                if not falhas_2fa:
                    falhas_2fa['r'] = _registar_falha_login(chave_ip, chave_global)

            resposta_2fa = verificar_segundo_factor(request, user, chave_ip, chave_global, _falha_2fa)
            if resposta_2fa is not None:
                fim = falhas_2fa.get('r', (0, None))[1]
                if fim:
                    _registar_bloqueio(request, user)
                    return _resposta_bloqueio(fim)
                return resposta_2fa

        bloqueio_login.limpar(chave_ip)

        # Registrar Log de Acesso
        LogAcesso.objects.create(
            escola=user.escola,
            usuario=user,
            ip=request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR', '127.0.0.1'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            tipo='LOGIN_SUCESSO'
        )

        from django.utils import timezone
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        user_data = UsuarioSerializer(user).data
        escola_data = None
        if user.escola_id:
            from apps.tenants.models import Escola
            from apps.tenants.serializers import EscolaListSerializer
            escola = Escola.objects.select_related('plano', 'pacote').prefetch_related('assinaturas__plano').filter(id=user.escola_id).first()
            if escola:
                escola_data = EscolaListSerializer(escola).data

        return Response({
            'success': True,
            'message': 'Autenticação realizada com sucesso',
            'data': {
                'user': user_data,
                'escola': escola_data,
                'tokens': {
                    'accessToken': data['access'],
                    'refreshToken': data['refresh'],
                }
            },
            'token': data['access'],
            'access': data['access'],
            'refresh': data['refresh'],
            'user': user_data
        }, status=status.HTTP_200_OK)

class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        user_data = UsuarioSerializer(request.user).data
        escola_data = None
        escola = get_tenant_escola(request)
        if escola:
            from apps.tenants.serializers import EscolaListSerializer
            escola_data = EscolaListSerializer(escola).data

        return Response({
            'success': True,
            'user': user_data,
            'tenant': escola_data,
            'escola': escola_data,
            'data': {
                'user': user_data,
                'tenant': escola_data,
                'escola': escola_data
            }
        })

class UserStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(request)
        qs = Usuario.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif getattr(request.user, 'role', '') != 'SUPERADMIN':
            qs = Usuario.objects.none()

        stats = qs.values('role').annotate(total=Count('id'))
        return Response({
            'success': True,
            'data': list(stats)
        })

class RedefinirSenhaView(APIView):
    permission_classes = [IsAuthenticated, IsDirectorEscola]

    def _executar(self, request, user_id):
        serializer = RedefinirSenhaSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'success': False, 'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        user = Usuario.objects.filter(id=user_id).first()
        if not user:
            return Response({'success': False, 'message': 'Utilizador não encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        if getattr(request.user, 'role', '') != 'SUPERADMIN' and user.escola != request.user.escola:
            return Response({'success': False, 'message': 'Sem permissão para alterar utilizador de outra escola.'}, status=status.HTTP_403_FORBIDDEN)

        def _auditar(acao, descricao):
            from .audit import registrar_auditoria
            fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
            registrar_auditoria(
                usuario=request.user, escola=user.escola, entidade='UTILIZADOR', acao=acao, objeto_id=user.id,
                descricao=descricao, ip=(fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or '127.0.0.1')

        repor_codigo = serializer.validated_data.get('repor_codigo', False) or bool(request.data.get('reporCodigo'))
        nova_senha = (
            serializer.validated_data.get('nova_senha')
            or serializer.validated_data.get('novaSenha')
            or request.data.get('nova_senha')
            or request.data.get('novaSenha')
            or request.data.get('senha')
            or ''
        ).strip()

        if repor_codigo:
            cod_padrao = (user.codigo_acesso or '').strip()
            if not cod_padrao:
                return Response({'success': False, 'message': 'Este utilizador não possui código oficial atribuído.'}, status=status.HTTP_400_BAD_REQUEST)
            from common.utils.senha_inicial import definir_senha_inicial, e_direccao, regra_senha_inicial
            nova_inicial = definir_senha_inicial(user)
            user.senha_redefinida = False
            user.save(update_fields=['password', 'senha_redefinida'])
            _auditar('REPOR_SENHA', f'{request.user.nome or request.user.email} repôs a senha de {user.nome} ({user.codigo_acesso}) para a senha inicial.')
            if e_direccao(user):
                # Direcção: senha aleatória nova, mostrada uma vez aqui e guardada cifrada no Cofre até ser mudada.
                return Response({
                    'success': True,
                    'message': f'Senha de {user.nome} reposta: a senha inicial nova é {nova_inicial} (entregue-a só à pessoa; fica também no Cofre até ela a mudar).',
                    'senha_inicial': nova_inicial,
                })
            return Response({
                'success': True,
                'message': f'Senha de {user.nome} reposta para a senha inicial: {regra_senha_inicial(user)}.',
            })

        if not nova_senha or len(nova_senha) < settings.MIN_SENHA_UTILIZADOR:
            return Response({'success': False, 'message': f'Informe uma nova palavra-passe (mínimo {settings.MIN_SENHA_UTILIZADOR} caracteres).'}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(nova_senha)
        user.senha_redefinida = not _e_senha_inicial(user, nova_senha)
        user.save(update_fields=['password', 'senha_redefinida'])
        _auditar('REDEFINIR_SENHA', f'{request.user.nome or request.user.email} redefiniu a senha de {user.nome} ({user.codigo_acesso}).')

        return Response({'success': True, 'message': f'Senha de {user.nome} redefinida com sucesso!'})

    def post(self, request, user_id):
        return self._executar(request, user_id)

    def put(self, request, user_id):
        return self._executar(request, user_id)


class AlterarMinhaSenhaView(APIView):
    """Permite que qualquer utilizador autenticado (GD, DP, SECR, Professor, DT, DC, Aluno) redefina a sua própria senha."""
    permission_classes = [IsAuthenticated]

    def _executar(self, request):
        from common.utils.senha_inicial import regra_senha_inicial
        user = request.user
        senha_atual = (request.data.get('senha_atual') or request.data.get('senhaAtual') or '').strip()
        nova_senha = (
            request.data.get('nova_senha')
            or request.data.get('novaSenha')
            or request.data.get('senha')
            or ''
        ).strip()

        if not nova_senha or len(nova_senha) < settings.MIN_SENHA_UTILIZADOR:
            return Response({
                'success': False,
                'message': f'A nova palavra-passe deve ter pelo menos {settings.MIN_SENHA_UTILIZADOR} caracteres.'
            }, status=status.HTTP_400_BAD_REQUEST)

        # A senha actual é SEMPRE exigida: um token roubado não basta para tomar a conta.
        # No 1.º acesso (senha_redefinida=False) a senha actual é a repetição do código oficial.
        if not senha_atual:
            return Response({
                'success': False,
                'message': f'Informe a senha actual (no 1.º acesso: {regra_senha_inicial(user)}).'
            }, status=status.HTTP_400_BAD_REQUEST)

        chave_falhas = f'troca_senha_falhas:{user.pk}'
        if cache.get(chave_falhas, 0) >= LOGIN_MAX_FALHAS:
            return Response({
                'success': False,
                'message': 'Demasiadas tentativas falhadas. Tente novamente dentro de alguns minutos.'
            }, status=status.HTTP_429_TOO_MANY_REQUESTS)

        from .serializers import _validar_senha_ou_codigo_inicial
        if not _validar_senha_ou_codigo_inicial(user, senha_atual):
            _incrementar_falhas(chave_falhas)
            return Response({
                'success': False,
                'message': f'A senha actual informada está incorrecta (se ainda não a mudou, é {regra_senha_inicial(user)}).'
            }, status=status.HTTP_400_BAD_REQUEST)
        cache.delete(chave_falhas)

        # A nova senha tem de ser realmente nova: repetir a inicial (telefone, data de nascimento ou código) deixaria
        # a conta em 1.º acesso e a trocar de senha em ciclo.
        if _e_senha_inicial(user, nova_senha):
            return Response({
                'success': False,
                'message': 'A nova palavra-passe não pode ser igual à inicial. Escolha outra.'
            }, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(nova_senha)
        user.senha_redefinida = True
        user.save(update_fields=['password', 'senha_redefinida'])

        return Response({
            'success': True,
            'message': 'A sua palavra-passe foi redefinida com sucesso!',
            'data': UsuarioSerializer(user).data
        })

    def post(self, request):
        return self._executar(request)

    def put(self, request):
        return self._executar(request)




from .models import LogAuditoria
from .serializers import LogAuditoriaSerializer

class AuditoriaListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        role = getattr(request.user, 'role', '')
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA']:
            return Response({'success': False, 'message': 'Acesso restrito à Direcção e Administração.'}, status=403)

        qs = LogAuditoria.objects.all()
        if role != 'SUPERADMIN' or not request.GET.get('todas_escolas'):
            if request.user.escola:
                qs = qs.filter(escola=request.user.escola)
            elif role != 'SUPERADMIN':
                qs = qs.none()

        entidade = request.GET.get('entidade')
        if entidade:
            qs = qs.filter(entidade__iexact=entidade)
        acao = request.GET.get('acao')
        if acao:
            qs = qs.filter(acao__iexact=acao)
        objeto_id = request.GET.get('objeto_id')
        if objeto_id:
            qs = qs.filter(objeto_id=objeto_id)

        # Filtros por data (AAAA-MM-DD), inclusivos
        from django.utils.dateparse import parse_date
        data_inicio = parse_date(request.GET.get('data_inicio') or '')
        data_fim = parse_date(request.GET.get('data_fim') or '')
        if data_inicio:
            qs = qs.filter(created_at__date__gte=data_inicio)
        if data_fim:
            qs = qs.filter(created_at__date__lte=data_fim)

        try:
            limite = max(1, min(int(request.GET.get('limit', 100)), 500))
        except Exception:
            limite = 100
        try:
            offset = max(0, int(request.GET.get('offset', 0)))
        except Exception:
            offset = 0

        total = qs.count()
        logs = qs[offset:offset + limite]
        serializer = LogAuditoriaSerializer(logs, many=True)
        return Response({'success': True, 'data': serializer.data, 'total': total, 'offset': offset, 'limit': limite})
