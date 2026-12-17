"""Definições: a escola escolhe os documentos PDF que levam a moldura «Losangos»."""
import io
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.documentos.services import pdf_service as ps
from apps.tenants import identidade_visual as iv
from apps.tenants.models import Escola, Plano

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

URL = '/api/v1/escola-admin/identidade-visual'
MOLDURA = URL + '/moldura/'
AZUL, VERMELHO = (30, 58, 138), (255, 0, 0)
DPI = 100
PX_POR_MM = DPI / 25.4


def _cliente(email):
    cliente = APIClient()
    token = cliente.post('/api/v1/auth/login/', {'email': email, 'password': 'PassX123!'}, format='json').data['token']
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return cliente


@pytest.fixture
def escolas(db):
    plano = Plano.objects.create(nome='PLANO_MOLDURA', preco=2000, duracao_dias=30)
    saida = []
    for n, letra in ((1, 'a'), (2, 'b')):
        e = Escola.objects.create(nome=f'Escola {letra}', nif_cnpj=f'30000000{n}', email=f'm{letra}@sige.mz',
                                  status='ATIVA', plano=plano)
        Usuario.objects.create_user(email=f'dir.m{letra}@sige.mz', password='PassX123!', role='ADMIN_ESCOLA', escola=e)
        saida.append(e)
    return (_cliente('dir.ma@sige.mz'), saida[0]), (_cliente('dir.mb@sige.mz'), saida[1])


# ------------------------------------------------------------------ geradores de teste (sem dados reais)
def _quadro(margem_mm, tamanho=A4):
    """PDF de uma página com um quadro vermelho a `margem_mm` do bordo (finge um documento de margens estreitas)."""
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=tamanho)
    c.setFillColorRGB(1, 0, 0)
    c.rect(margem_mm * mm, margem_mm * mm, tamanho[0] - 2 * margem_mm * mm, tamanho[1] - 2 * margem_mm * mm, stroke=0, fill=1)
    c.showPage()
    c.save()
    return buf.getvalue()


def _gerador(tipo, margem_mm=5, tamanho=A4):
    @iv.documento(tipo)
    def gerar(escola):
        return _quadro(margem_mm, tamanho)
    return gerar


def _nativo(tipo):
    """Gerador que desenha a moldura sozinho, como os certificados, boletins, etc."""
    @iv.documento(tipo)
    def gerar(escola):
        buf = io.BytesIO()
        c = rl_canvas.Canvas(buf, pagesize=A4)
        ps.desenhar_moldura_e_marca_dagua(c, SimpleNamespace(pagesize=A4), 'simples', marca_dagua=False, escola=escola)
        c.showPage()
        c.save()
        return buf.getvalue()
    return gerar


def _imagem(pdf):
    pagina = fitz.open(stream=pdf, filetype='pdf')[0]
    pix = pagina.get_pixmap(dpi=DPI, alpha=False)
    return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)


def _caixa(img, rgb, tol=70):
    mascara = None
    for canal, alvo in zip(img.split(), rgb):
        parcial = canal.point(lambda v, a=alvo: 255 if abs(v - a) <= tol else 0)
        mascara = parcial if mascara is None else ImageChops.multiply(mascara, parcial)
    return mascara.getbbox()


def _escolher(cliente, **documentos):
    res = cliente.put(MOLDURA, {'documentos': documentos}, format='json')
    assert res.status_code == 200, res.data
    return res.data['data']


def _contar(monkeypatch):
    chamadas = []
    original = iv.sobrepor_moldura
    monkeypatch.setattr(iv, 'sobrepor_moldura', lambda pdf: chamadas.append(1) or original(pdf))
    return chamadas


# ------------------------------------------------------------------ estado e API
def test_por_omissao_so_os_documentos_que_ja_tinham_moldura_a_levam(escolas):
    (cliente, _), _ = escolas
    dados = cliente.get(URL).data['data']
    efectivo = dados['efectivo']['moldura']
    assert {d for d, v in efectivo.items() if v} == set(iv.MOLDURA_NATIVA)
    assert 'folha_resposta' not in efectivo                       # a leitura óptica nunca leva moldura
    assert next(d for d in dados['documentos'] if d['chave'] == 'folha_resposta')['moldura'] is False
    assert next(d for d in dados['documentos'] if d['chave'] == 'pauta')['moldura'] is True


def test_escolher_documentos_e_isolamento_entre_escolas(escolas):
    (ca, a), (cb, b) = escolas
    dados = _escolher(ca, pauta=True, certificado=False)
    assert dados['efectivo']['moldura']['pauta'] is True and dados['efectivo']['moldura']['certificado'] is False
    a.refresh_from_db()
    assert a.identidade_visual['moldura'] == {'pauta': True, 'certificado': False}
    b.refresh_from_db()
    assert 'moldura' not in (b.identidade_visual or {}) or b.identidade_visual['moldura'] == {}
    assert cb.get(URL).data['data']['efectivo']['moldura']['certificado'] is True      # a outra escola não mudou


def test_voltar_ao_que_o_documento_faz_sozinho_nao_guarda_excepcao(escolas):
    (ca, a), _ = escolas
    _escolher(ca, certificado=False)
    _escolher(ca, certificado=True)
    a.refresh_from_db()
    assert a.identidade_visual['moldura'] == {}


def test_documento_invalido_ou_valor_invalido_e_recusado(escolas):
    (ca, a), _ = escolas
    for corpo in ({'folha_resposta': True}, {'inexistente': True}, {'pauta': 'sim'}, {}):
        res = ca.put(MOLDURA, {'documentos': corpo}, format='json')
        assert res.status_code == 400, corpo
    a.refresh_from_db()
    assert not (a.identidade_visual or {}).get('moldura')


def test_so_a_direccao_escolhe(escolas):
    (_, a), _ = escolas
    Usuario.objects.create_user(email='prof.m@sige.mz', password='PassX123!', role='PROFESSOR', escola=a)
    res = _cliente('prof.m@sige.mz').put(MOLDURA, {'documentos': {'pauta': True}}, format='json')
    assert res.status_code in (401, 403)


def test_escolher_a_moldura_nao_mexe_nos_logotipos(escolas):
    (ca, a), _ = escolas
    antes = ca.get(URL).data['data']
    _escolher(ca, pauta=True)
    depois = ca.get(URL).data['data']
    assert depois['efectivo']['cabecalho'] == antes['efectivo']['cabecalho']
    assert depois['efectivo']['marca_dagua'] == antes['efectivo']['marca_dagua']


# ------------------------------------------------------------------ no PDF
def test_documento_sem_escolha_e_sem_moldura_nativa_sai_como_estava(escolas):
    _, (_, b) = escolas
    pdf = _gerador('pauta')(b)
    assert _caixa(_imagem(pdf), AZUL) is None


def test_documento_escolhido_leva_a_moldura_sem_tocar_no_conteudo(escolas):
    (ca, a), _ = escolas
    _escolher(ca, pauta=True)
    a.refresh_from_db()
    img = _imagem(_gerador('pauta', margem_mm=5)(a))            # conteúdo a 5 mm: dentro da moldura
    assert _caixa(img, AZUL) is not None                         # a moldura saiu
    x0, y0, x1, y1 = _caixa(img, VERMELHO)
    reserva = 11.5 * PX_POR_MM
    assert x0 >= reserva - 2 and y0 >= reserva - 2
    assert x1 <= img.width - reserva + 2 and y1 <= img.height - reserva + 2


def test_conteudo_que_ja_cabe_nao_e_reduzido(escolas):
    (ca, a), _ = escolas
    _escolher(ca, pauta=True)
    a.refresh_from_db()
    sem = _caixa(_imagem(_quadro(20)), VERMELHO)
    com = _caixa(_imagem(_gerador('pauta', margem_mm=20)(a)), VERMELHO)
    assert all(abs(p - q) <= 1 for p, q in zip(sem, com))


def test_pagina_horizontal_e_varias_paginas(escolas):
    (ca, a), _ = escolas
    _escolher(ca, caderneta=True, estatistica=True)
    a.refresh_from_db()
    img = _imagem(_gerador('estatistica', 4, landscape(A4))(a))
    x0, y0, x1, y1 = _caixa(img, VERMELHO)
    assert img.width > img.height and x0 >= 11.5 * PX_POR_MM - 2 and x1 <= img.width - 11.5 * PX_POR_MM + 2

    @iv.documento('estatistica')
    def duas_paginas(escola):
        buf = io.BytesIO()
        c = rl_canvas.Canvas(buf, pagesize=A4)
        for _ in range(2):
            c.rect(10 * mm, 10 * mm, 50 * mm, 50 * mm, stroke=1, fill=0)
            c.showPage()
        c.save()
        return buf.getvalue()
    pdf = duas_paginas(a)
    assert len(fitz.open(stream=pdf, filetype='pdf')) == 2
    assert all(_caixa(_imagem(pdf), AZUL) for _ in range(1))


def test_documento_nativo_leva_por_omissao_e_nao_repete_a_moldura(escolas, monkeypatch):
    (ca, a), _ = escolas
    chamadas = _contar(monkeypatch)
    assert _caixa(_imagem(_nativo('certificado')(a)), AZUL) is not None
    _escolher(ca, certificado=True)                               # igual ao que já fazia: continua a haver uma só
    a.refresh_from_db()
    assert _caixa(_imagem(_nativo('certificado')(a)), AZUL) is not None
    assert chamadas == []                                         # nunca sobreposta a uma moldura já desenhada


def test_documento_nativo_sem_moldura_quando_a_escola_desmarca(escolas, monkeypatch):
    (ca, a), _ = escolas
    chamadas = _contar(monkeypatch)
    _escolher(ca, certificado=False)
    a.refresh_from_db()
    assert _caixa(_imagem(_nativo('certificado')(a)), AZUL) is None
    assert chamadas == []                                         # desmarcado não é sobreposto


def test_documento_dentro_de_outro_nao_repete_a_moldura(escolas, monkeypatch):
    (ca, a), _ = escolas
    _escolher(ca, lista=True)
    a.refresh_from_db()
    chamadas = _contar(monkeypatch)

    @iv.documento('lista')
    def lote(escola):
        return _nativo('certificado')(escola)
    assert _caixa(_imagem(lote(a)), AZUL) is not None
    assert chamadas == []


def test_folha_de_resposta_nunca_leva_moldura(escolas, monkeypatch):
    (_, a), _ = escolas
    a.identidade_visual = {'moldura': {'folha_resposta': True}}   # mesmo que algo o forçasse
    a.save(update_fields=['identidade_visual'])
    chamadas = _contar(monkeypatch)
    pdf = _gerador('folha_resposta', margem_mm=5)(a)
    assert chamadas == [] and _caixa(_imagem(pdf), AZUL) is None


def test_ficheiros_que_nao_sao_pdf_ficam_como_estao(escolas):
    (ca, a), _ = escolas
    _escolher(ca, pauta=True)
    a.refresh_from_db()

    @iv.documento('pauta')
    def excel(escola):
        return b'PK\x03\x04 conteudo xlsx'
    assert excel(a) == b'PK\x03\x04 conteudo xlsx'


def test_falha_ao_pôr_a_moldura_nao_impede_o_documento(escolas, monkeypatch):
    (ca, a), _ = escolas
    _escolher(ca, pauta=True)
    a.refresh_from_db()
    monkeypatch.setattr(iv, 'sobrepor_moldura', lambda pdf: (_ for _ in ()).throw(RuntimeError('falhou')))
    original = _quadro(5)

    @iv.documento('pauta')
    def gerar(escola):
        return original
    assert gerar(a) == original


def test_amostra_do_documento_mostra_a_escolha(escolas):
    (ca, a), _ = escolas
    _escolher(ca, pauta=True, certificado=False)
    a.refresh_from_db()
    com = _imagem(ps.gerar_amostra_identidade_pdf(a, 'pauta', 'Pautas'))
    sem = _imagem(ps.gerar_amostra_identidade_pdf(a, 'certificado', 'Certificados'))
    assert _caixa(com, AZUL, tol=40) is not None
    assert _caixa(sem, AZUL, tol=15) is None or _caixa(sem, AZUL, tol=15)[2] - _caixa(sem, AZUL, tol=15)[0] < sem.width * 0.8
