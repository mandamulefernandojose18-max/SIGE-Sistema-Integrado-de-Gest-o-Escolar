"""Barreira central da API para os perfis do portal (ALUNO e ENCARREGADO) e para as provas por libertar.

Recusa por omissão: o aluno e o encarregado só chegam às rotas escritas aqui. As listagens permitidas continuam
a ser filtradas ao próprio aluno / educandos dentro de cada vista.
"""
import re

from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

PERFIS_PORTAL = frozenset({'ALUNO', 'ENCARREGADO'})
PERFIS_PROVAS = frozenset({'SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'PROFESSOR'})

UUID = r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'

# Caminhos depois de /api/v1/ — expressões completas (fullmatch), sem barra inicial
LEITURA_PORTAL = [re.compile(p) for p in (
    r'auth/(?!usuarios)[\w/-]*',
    r'health/?',
    r'dashboard/sintese/?',                           # resumo do próprio portal (a vista limita ao próprio aluno)
    r'geografia(/[\w/-]*)?',
    r'alunos/?',
    rf'alunos/{UUID}/?',
    r'alunos/me(/[\w/-]*)?',
    r'alunos/perfil/me/?',
    r'alunos/presencas(/[\w/-]*)?',
    r'(documentos|impressao)/(comunicados|calendario)(/[\w/-]*)?',
    r'(turmas|escola-admin/turmas)/?',
    r'(turmas|escola-admin/turmas)/horarios(/[\w/-]*)?',
    r'disciplinas(/[\w/-]*)?',
    r'plano-curricular/estrutura/?',
    r'professores/?',
    r'(escola-admin/)?anos-letivos(/[\w/-]*)?',
    r'material-escolar(/[\w/-]*)?',
    r'assistente/[\w/-]*',
    r'pagamentos/?',
    rf'pagamentos/{UUID}/?',
    r'certificados/verificar/[^/]+/?',
    r'site/[\w/-]*',
    r'saas/minha-assinatura/?',                       # a vista recusa com a sua própria explicação
)]

ESCRITA_PORTAL = [re.compile(p) for p in (
    r'auth/(login|token|logout|refresh|minha-senha)(/[\w/-]*)?',
    r'auth/2fa/[\w-]+/?',
    r'assistente/(perguntar|feedback)/?',
    r'site/contacto/?',
    r'alunos/me/pagamentos/?',                       # comunica o pagamento; quem o confirma é a escola
    r'avisos-sector/?',                              # «Notificar»: só o que o servidor permite ao portal
    r'(turmas|escola-admin/turmas)/horarios/visto/?',  # marca como visto o aviso de horário actualizado
    rf'alunos/presencas/({UUID}/)?pedir-justificacao/?',
)]

# Docente só de planos de aula: entra, troca a senha e usa as suas rotas. Recusa tudo o resto.
ROTAS_DOCENTE_PLANOS = [re.compile(p) for p in (
    r'auth/(login|token|logout|refresh|me|minha-senha)/?',
    r'auth/2fa/[\w-]+/?',
    r'health/?',
    r'planos-docente/(opcoes|planos|assinatura)(/[\w-]+)*/?',
)]

# Documentos de um aluno: o identificador tem de ser o próprio aluno, um educando ou um pagamento seu
DOCUMENTO_DO_ALUNO = re.compile(rf'(documentos|impressao)/(boletim|declaracao|certificado|ficha|recibo|matricula)/({UUID})(/(pdf|docx))?/?')

_API = re.compile(r'^/api/(v1/?)?')
_PROVAS = re.compile(r'^/(api/v1/?)?ferramentas/?provas-anti-ia/(?!.*verificar)')


def _utilizador(request):
    """O utilizador do pedido, por qualquer das vias que as vistas aceitam (sessão ou cabeçalho Bearer)."""
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        return user
    cabecalho = request.headers.get('Authorization') or ''
    token = cabecalho.split(' ', 1)[1].strip() if cabecalho.lower().startswith('bearer ') else ''
    if not token:
        return None
    try:
        from rest_framework_simplejwt.authentication import JWTAuthentication
        autenticacao = JWTAuthentication()
        return autenticacao.get_user(autenticacao.get_validated_token(token))
    except Exception:
        return None  # token inválido: a própria vista responde 401


def _documento_proprio(user, identificador):
    from apps.alunos.educando import educandos_ids
    ids = {str(i).lower() for i in educandos_ids(user)}
    if identificador.lower() in ids:
        return True
    from apps.pagamentos.models import Pagamento
    return Pagamento.objects.filter(id=identificador, aluno_id__in=educandos_ids(user)).exists()


def portal_pode(user, metodo, caminho):
    """O aluno/encarregado pode fazer `metodo` em `caminho` (request.path_info)?"""
    prefixo = _API.match(caminho)
    if not prefixo:
        return False
    resto = caminho[prefixo.end():]
    if metodo in ('GET', 'HEAD'):
        documento = DOCUMENTO_DO_ALUNO.fullmatch(resto)
        if documento:
            return _documento_proprio(user, documento.group(3))
        return any(p.fullmatch(resto) for p in LEITURA_PORTAL)
    return any(p.fullmatch(resto) for p in ESCRITA_PORTAL)


def _recusa(mensagem):
    return JsonResponse({'success': False, 'message': mensagem}, status=403)


class BarreiraPerfisMiddleware(MiddlewareMixin):
    def process_request(self, request):
        caminho = request.path_info
        if request.method == 'OPTIONS' or not caminho.startswith(('/api/', '/ferramentas')):
            return None
        user = _utilizador(request)
        if user is None:
            return None
        perfil = getattr(user, 'role', '')
        if perfil == 'DOCENTE_PLANOS':
            prefixo = _API.match(caminho)
            if not prefixo or not any(p.fullmatch(caminho[prefixo.end():]) for p in ROTAS_DOCENTE_PLANOS):
                return _recusa('A sua conta só tem acesso aos planos de aula.')
        elif perfil in PERFIS_PORTAL:
            if not portal_pode(user, request.method, caminho):
                return _recusa('O seu perfil não tem permissão para esta operação.')
        elif _PROVAS.match(caminho) and perfil not in PERFIS_PROVAS and not user.is_superuser:
            return _recusa('As provas só estão disponíveis a professores e à direcção.')
        return None
