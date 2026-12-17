"""Moldura oficial «Losangos» dos documentos PDF (certificados, declarações, boletins...)."""
import io
from types import SimpleNamespace

from reportlab import rl_config
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as rl_canvas

from apps.documentos.services import pdf_service as ps

AZUL_RG = b'.117647 .227451 .541176'          # #1E3A8A como o ReportLab o escreve


def _pdf(moldura, pagesize=A4):
    """PDF de uma pagina so com a moldura, com o conteudo em texto simples para se poder inspeccionar."""
    buf = io.BytesIO()
    a85 = rl_config.useA85
    rl_config.useA85 = 0
    try:
        c = rl_canvas.Canvas(buf, pagesize=pagesize, pageCompression=0)
        ps.desenhar_moldura_e_marca_dagua(c, SimpleNamespace(pagesize=pagesize), moldura, marca_dagua=False)
        c.showPage()
        c.save()
    finally:
        rl_config.useA85 = a85
    return buf.getvalue()


def test_a4_tem_206_losangos_e_um_em_cada_canto():
    l, a = A4
    pts = ps.centros_losangos_moldura(l, a)
    assert len(pts) == 206                       # 43 em cima + 43 em baixo + 60 + 60 nas laterais
    c = ps.MOLDURA_CENTRO_LOSANGOS
    for canto in [(c, c), (l - c, c), (c, a - c), (l - c, a - c)]:
        assert any(abs(x - canto[0]) < 1e-6 and abs(y - canto[1]) < 1e-6 for x, y in pts)


def test_losangos_cabem_na_margem_de_1_cm_e_nao_se_tocam():
    for tamanho in (A4, landscape(A4)):
        l, a = tamanho
        pts = ps.centros_losangos_moldura(l, a)
        m = ps.MOLDURA_LOSANGO_METADE
        for x, y in pts:
            assert x - m >= 0.6 * cm and x + m <= l - 0.6 * cm   # dentro das duas linhas
            assert y - m >= 0.6 * cm and y + m <= a - 0.6 * cm
        assert len(set((round(x, 3), round(y, 3)) for x, y in pts)) == len(pts)   # sem repetidos
        assert ps.MOLDURA_LINHA_INTERIOR < 1.0 * cm            # a moldura inteira fica dentro da margem de 1 cm


def test_pdf_certificado_e_declaracao_usam_a_mesma_moldura_azul():
    for nome in ('dupla', 'simples'):
        bruto = _pdf(nome)
        assert bruto.startswith(b'%PDF')
        assert AZUL_RG in bruto                   # azul institucional #1E3A8A
        assert b'.066667 .066667 .066667' not in bruto      # sem a antiga moldura preta (#111111)
        assert b' re S' in bruto and b' f' in bruto         # duas linhas (rect) e os losangos preenchidos


def test_sem_moldura_nao_desenha_nada():
    for nome in (None, 'nenhuma'):
        assert AZUL_RG not in _pdf(nome)


def test_moldura_funciona_em_pagina_horizontal():
    assert AZUL_RG in _pdf('simples', landscape(A4))
