"""Troca obrigatória da senha inicial (1.º acesso).

A senha inicial é formada com dados pessoais (aluno: data de nascimento; restantes: telefone) e o código de entrada é
sequencial, por isso uma conta que nunca trocou a senha é facilmente adivinhável. Com `EXIGIR_TROCA_PRIMEIRO_ACESSO`
ligado, a API recusa tudo (excepto entrar, sair, a troca da própria senha e o 2FA) a quem ainda tem `senha_redefinida=False`.

A recusa é um 403 com `codigo: PRIMEIRO_ACESSO`; o painel reconhece-o e abre logo a janela de troca de senha.
O Super Admin fica de fora (conta de plataforma, protegida por 2FA e pelo bloqueio de entrada). Para o aluno, o
encarregado e o docente dos planos de aula a troca é facultativa (`PERFIS_ISENTOS`).
Desligado por omissão: ligar só depois de os utilizadores terem sido avisados (o painel pede a troca no início da sessão).
"""
import re

from django.conf import settings
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

from .portal import _API, _utilizador

# Caminhos depois de /api/v1/ que continuam abertos a quem ainda não trocou a senha
PERMITIDOS = [re.compile(p) for p in (
    r'auth/(login|token|logout|refresh|me|minha-senha)/?',
    r'auth/2fa/[\w-]+/?',
    r'health/?',
    r'certificados/verificar/[^/]+/?',
    r'site/[\w/-]*',
)]

PERFIS_ISENTOS = ('SUPERADMIN', 'ALUNO', 'ENCARREGADO', 'DOCENTE_PLANOS')

MENSAGEM = 'Por segurança, defina a sua própria palavra-passe antes de continuar.'


class PrimeiroAcessoMiddleware(MiddlewareMixin):
    def process_request(self, request):
        if not getattr(settings, 'EXIGIR_TROCA_PRIMEIRO_ACESSO', False):
            return None
        caminho = request.path_info
        if request.method == 'OPTIONS' or not caminho.startswith(('/api/', '/ferramentas')):
            return None
        user = _utilizador(request)
        if user is None or getattr(user, 'senha_redefinida', True):
            return None
        if getattr(user, 'role', '') in PERFIS_ISENTOS or getattr(user, 'is_superuser', False):
            return None
        prefixo = _API.match(caminho)
        resto = caminho[prefixo.end():] if prefixo else ''
        if prefixo and any(p.fullmatch(resto) for p in PERMITIDOS):
            return None
        return JsonResponse({'success': False, 'codigo': 'PRIMEIRO_ACESSO', 'message': MENSAGEM}, status=403)
