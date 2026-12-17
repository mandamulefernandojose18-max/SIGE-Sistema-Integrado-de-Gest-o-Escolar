"""A cor da barra de título escolhida pela escola não pode prejudicar a leitura óptica da folha de resposta.

O leitor trata a tinta viva que não é azul (vermelho, verde, laranja...) como «tinta do professor» e apaga-a: as barras
da grelha, que fazem parte do modelo de alinhamento, ficariam brancas na digitalização. Estes testes desenham a folha
com várias cores de título, fotografam-na (perspectiva, sombra, ruído) e exigem a leitura exacta.
"""
import numpy as np
import pytest

cv2 = pytest.importorskip('cv2')
pytest.importorskip('fitz')

from apps.documentos.services import folha_resposta_service as fr  # noqa: E402
from apps.notas import omr_servico as omr  # noqa: E402
from tests.test_omr_leitura import (  # noqa: E402
    DPI, GABARITO, _desenhar_folha_pdf, _fotografar, _pintar, _renderizar,
)

CORES = ['#8B1A1A', '#B91C1C', '#C2410C', '#15803D', '#166534', '#6D28D9', '#0E7490', '#7C2D12', '#111111', '#1E3A8A']


@pytest.mark.parametrize('cor', CORES)
def test_le_a_folha_com_qualquer_cor_de_titulo(monkeypatch, cor):
    from reportlab.lib import colors
    monkeypatch.setattr(fr, '_azul', lambda: colors.HexColor(cor))
    n, n_alt = 20, 4
    img = _renderizar(_desenhar_folha_pdf(n, n_alt, com_qr=False))
    img = _pintar(img, n, n_alt, {q + 1: GABARITO[q] for q in range(n)})
    foto = _fotografar(img)
    res = omr.ler_pagina(foto, n, n_alt, procurar_qr=False)
    assert res['respostas'] == GABARITO
    # a folha tem de alinhar com margem larga (era 0,505 com tinta vermelha ou verde, no limiar de 0,50)
    alinhada = omr._alinhar_folha(cv2, np, foto, n, n_alt)
    assert alinhada['corr'] > 0.8
