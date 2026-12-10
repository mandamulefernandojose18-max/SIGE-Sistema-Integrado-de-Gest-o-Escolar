"""Bloqueio da entrada após credenciais erradas.

Regra: 3 falhas seguidas (palavra-passe ou código 2FA) do mesmo identificador e da mesma origem
trancam a entrada desse identificador, a partir dessa origem, durante 2 horas. Ao fim das 2 horas
abre sozinha. Para travar ataques distribuídos, 10 falhas de qualquer origem trancam o identificador
em todo o lado, também por 2 horas.

Durante o bloqueio nenhuma tentativa é verificada (nem com a palavra-passe certa) e as tentativas
não prolongam o prazo. Uma entrada bem-sucedida zera o contador dessa origem.
O estado fica na base de dados para valer em todos os processos do servidor.
"""
import hashlib
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import BloqueioLogin

MAX_FALHAS = 3            # por (identificador, origem)
MAX_FALHAS_GLOBAL = 10    # por identificador, de qualquer origem
DURACAO = timedelta(hours=2)


def _hash(texto):
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def chaves(identificador, origem):
    """Devolve (chave_origem, chave_global) para o identificador, ou (None, None) se vier vazio."""
    ident = str(identificador or '').strip().lower()
    if not ident:
        return None, None
    h = _hash(ident)
    return _hash(f'origem:{h}:{origem}'), _hash(f'global:{h}')


def bloqueado_ate(*chaves_):
    """Fim do bloqueio mais longo ainda activo entre as chaves dadas, ou None."""
    lista = [c for c in chaves_ if c]
    if not lista:
        return None
    return (BloqueioLogin.objects.filter(chave__in=lista, bloqueado_ate__gt=timezone.now())
            .order_by('-bloqueado_ate').values_list('bloqueado_ate', flat=True).first())


def registar_falha(chave, maximo):
    """Conta uma falha. Devolve (falhas, bloqueado_ate ou None)."""
    if not chave:
        return 0, None
    agora = timezone.now()
    with transaction.atomic():
        reg, _ = BloqueioLogin.objects.select_for_update().get_or_create(
            chave=chave, defaults={'primeira_falha': agora})
        if reg.bloqueado_ate and reg.bloqueado_ate > agora:
            return reg.falhas, reg.bloqueado_ate
        if reg.bloqueado_ate or agora - reg.primeira_falha > DURACAO:
            # Bloqueio já cumprido, ou falhas antigas: recomeça a contagem.
            reg.falhas = 0
            reg.primeira_falha = agora
            reg.bloqueado_ate = None
        reg.falhas += 1
        if reg.falhas >= maximo:
            reg.bloqueado_ate = agora + DURACAO
        reg.save()
    if reg.bloqueado_ate:
        # Arrumação: registos sem actividade há mais de um dia já não servem para nada.
        BloqueioLogin.objects.filter(atualizado_em__lt=agora - timedelta(days=1)).delete()
    return reg.falhas, reg.bloqueado_ate


def limpar(chave):
    if chave:
        BloqueioLogin.objects.filter(chave=chave).delete()
