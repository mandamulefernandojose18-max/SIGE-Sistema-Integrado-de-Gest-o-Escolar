"""Numeração dos documentos de cobrança, por escola e por ano.

  Recibo (só depois de pago)         REC-2026-00042
  Guia de cobrança (por pagar)       GC-2026-00123

Cada escola numera de 1 em diante em cada ano, sem saltos nem repetições: a linha da sequência é bloqueada ao
emitir, por isso dois pedidos simultâneos nunca recebem o mesmo número. Um recibo só existe depois do pagamento;
antes disso a cobrança tem a sua guia. É este o único sítio que cria estes números (liquidação na escola,
carteira móvel / gateway, geração em lote e documentos).
"""
import re

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Pagamento, SequenciaDocumento

ROTULOS = {'REC': 'Recibo', 'GC': 'Guia de cobrança'}
_CAMPOS = {'REC': 'recibo_numero', 'GC': 'guia_numero'}


def formatar_numero(tipo, ano, sequencia):
    return f'{tipo}-{ano}-{int(sequencia):05d}'


def esta_pago(pagamento):
    """Mesmo critério dos documentos: PAGO com data de pagamento ou valor liquidado."""
    estado = str(getattr(pagamento, 'status', '') or '').upper().strip()
    valor_pago = float(getattr(pagamento, 'valor_pago', 0) or 0)
    return estado == 'PAGO' and (bool(getattr(pagamento, 'data_pagamento', None)) or valor_pago > 0)


def _maior_ja_emitido(escola, tipo, ano):
    """Maior sequência já gravada nos pagamentos da escola neste ano (a sequência continua depois dela)."""
    campo = _CAMPOS[tipo]
    padrao = re.compile(rf'^{tipo}-{ano}-(\d+)$')
    maior = 0
    valores = Pagamento.objects.filter(escola=escola, **{f'{campo}__startswith': f'{tipo}-{ano}-'}).values_list(campo, flat=True)
    for valor in valores:
        achado = padrao.match(valor or '')
        if achado:
            maior = max(maior, int(achado.group(1)))
    return maior


def reservar_numeros(escola, tipo, quantidade=1, ano=None):
    """Reserva `quantidade` números seguidos e devolve-os (ex.: ['REC-2026-00042'])."""
    if tipo not in _CAMPOS:
        raise ValueError(f'Tipo de documento desconhecido: {tipo}')
    quantidade = max(int(quantidade), 0)
    ano = int(ano or timezone.now().year)
    if quantidade == 0:
        return []
    ultimo_erro = None
    for _ in range(3):
        try:
            with transaction.atomic():
                seq = SequenciaDocumento.objects.select_for_update().filter(escola=escola, ano=ano, tipo=tipo).first()
                if seq is None:
                    seq = SequenciaDocumento.objects.create(escola=escola, ano=ano, tipo=tipo,
                                                            ultimo=_maior_ja_emitido(escola, tipo, ano))
                inicio = seq.ultimo
                seq.ultimo = inicio + quantidade
                seq.save(update_fields=['ultimo'])
            return [formatar_numero(tipo, ano, inicio + i + 1) for i in range(quantidade)]
        except IntegrityError as erro:   # outro pedido criou a linha ao mesmo tempo: repete
            ultimo_erro = erro
    raise ultimo_erro


def proximo_numero(escola, tipo, ano=None):
    return reservar_numeros(escola, tipo, 1, ano)[0]


def _gravar_se_vazio(pagamento, tipo):
    """Dá o número ao pagamento só se ainda não tiver (dois pedidos em simultâneo ficam com o mesmo, o do primeiro)."""
    campo = _CAMPOS[tipo]
    if getattr(pagamento, campo, None):
        return getattr(pagamento, campo)
    numero = proximo_numero(pagamento.escola, tipo)
    vazio = _vazio(campo)
    gravados = Pagamento.objects.filter(pk=pagamento.pk).filter(vazio).update(**{campo: numero})
    if gravados:
        setattr(pagamento, campo, numero)
    else:
        setattr(pagamento, campo, Pagamento.objects.values_list(campo, flat=True).get(pk=pagamento.pk))
    return getattr(pagamento, campo)


def _vazio(campo):
    from django.db.models import Q
    return Q(**{f'{campo}__isnull': True}) | Q(**{campo: ''})


def garantir_recibo(pagamento):
    """Número do recibo de um pagamento já liquidado (emite-o se faltar, ex.: pagamentos antigos)."""
    return _gravar_se_vazio(pagamento, 'REC')


def garantir_guia(pagamento):
    """Número da guia de cobrança de um pagamento por pagar (emite-o se faltar, ex.: cobranças antigas)."""
    return _gravar_se_vazio(pagamento, 'GC')


def numero_do_documento(pagamento):
    """(rótulo, número) do documento que a cobrança tem neste momento: Recibo se paga, Guia de cobrança se não."""
    if esta_pago(pagamento):
        return ROTULOS['REC'], garantir_recibo(pagamento)
    return ROTULOS['GC'], garantir_guia(pagamento)
