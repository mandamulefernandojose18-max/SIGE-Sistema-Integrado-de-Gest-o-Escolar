# -*- coding: utf-8 -*-
"""Gera o roteiro rápido e o cartaz de cada portal (PDF), com a simulação em PC e telemóvel.

Uso:  node docs/manuais/capturar_ecras.js            (actualiza os ecrãs e os menus)
      backend\\venv\\Scripts\\python.exe docs\\manuais\\gerar_material.py
Regras: docs/REGRAS_EXCEL_E_PDF.md (Times New Roman, cabeçalhos centrados, sem sobreposição).
"""
import io
import json
from pathlib import Path

from PIL import Image
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A3, A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (CondPageBreak, Flowable, KeepTogether, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from conteudo_portais import DESCRICOES, ENTRAR, PORTAIS

AQUI = Path(__file__).resolve().parent
ECRAS = AQUI / 'ecras'
SAIDA = AQUI.parents[1] / 'backend' / 'material_portais'   # só a API do Super Administrador os entrega
LOGO = AQUI.parents[1] / 'frontend' / 'icons' / 'icon-512.png'
URL = 'https://sigeima.duckdns.org/'
URL_ENTRADA = URL + 'login'

for _nome, _ficheiro in (('TNR', 'times.ttf'), ('TNR-B', 'timesbd.ttf'),
                         ('TNR-I', 'timesi.ttf'), ('TNR-BI', 'timesbi.ttf')):
    pdfmetrics.registerFont(TTFont(_nome, str(Path('C:/Windows/Fonts') / _ficheiro)))
pdfmetrics.registerFontFamily('TNR', normal='TNR', bold='TNR-B', italic='TNR-I', boldItalic='TNR-BI')

AZUL = HexColor('#1E3A8A')
DOURADO = HexColor('#C9A227')
ZEBRA = HexColor('#F1F5F9')
CINZA = HexColor('#94A3B8')
TEXTO = HexColor('#111827')
APARELHO = HexColor('#1F2937')


def estilo(nome, tam=12, entre=18, fonte='TNR', cor=TEXTO, **kw):
    return ParagraphStyle(nome, fontName=fonte, fontSize=tam, leading=entre, textColor=cor, **kw)


CORPO = estilo('corpo', spaceAfter=4)
CELULA = estilo('celula', entre=15)
CELULA_B = estilo('celulaB', entre=15, fonte='TNR-B')
CABECA = estilo('cabeca', entre=15, fonte='TNR-B', cor=white, alignment=1)
H1 = estilo('h1', 14, 20, 'TNR-B', AZUL, spaceBefore=10, spaceAfter=6, keepWithNext=1)
PASSO = estilo('passo', leftIndent=18, firstLineIndent=-18, spaceAfter=1)
NOTA = estilo('nota', fonte='TNR-I', spaceBefore=4, spaceAfter=4)
LEGENDA = estilo('legenda', 12, 15, 'TNR-I', alignment=1)


# ---------------------------------------------------------------- Aparelhos simulados
_cache = {}


def _imagem(caminho, proporcao=None):
    """Lê o ecrã capturado (recorta o topo à proporção pedida) e comprime-o."""
    chave = (caminho, proporcao)
    if chave not in _cache:
        im = Image.open(caminho).convert('RGB')
        if proporcao:
            altura = min(im.height, round(im.width / proporcao))
            im = im.crop((0, 0, im.width, altura))
        im.thumbnail((1500, 1600))
        dados = io.BytesIO()
        im.save(dados, 'JPEG', quality=88)
        dados.seek(0)
        _cache[chave] = (ImageReader(dados), im.width / im.height)
    return _cache[chave]


def computador(c, x, y, largura, chave):
    """Portátil: (x, y) é o canto inferior esquerdo da base. Devolve a altura ocupada."""
    img, prop = _imagem(ECRAS / f'{chave}_pc.png')
    margem = largura * 0.018
    ecra_l = largura * 0.90
    ecra_a = (ecra_l - 2 * margem) / prop
    tampa_a = ecra_a + 2 * margem
    base_a = largura * 0.028
    tx = x + (largura - ecra_l) / 2
    c.saveState()
    c.setFillColor(APARELHO)
    c.roundRect(tx, y + base_a, ecra_l, tampa_a, margem * 1.4, stroke=0, fill=1)
    c.drawImage(img, tx + margem, y + base_a + margem, ecra_l - 2 * margem, ecra_a)
    c.setFillColor(CINZA)
    c.roundRect(x, y, largura, base_a, base_a / 2, stroke=0, fill=1)
    c.setFillColor(APARELHO)
    c.roundRect(x + largura * 0.43, y + base_a * 0.55, largura * 0.14, base_a * 0.45, base_a * 0.2, stroke=0, fill=1)
    c.restoreState()
    return tampa_a + base_a


def telemovel(c, x, y, largura, ficheiro):
    img, prop = _imagem(ECRAS / ficheiro)
    margem = largura * 0.045
    ecra_l = largura - 2 * margem
    ecra_a = ecra_l / prop
    topo = largura * 0.11
    altura = ecra_a + topo * 2
    c.saveState()
    c.setFillColor(APARELHO)
    c.roundRect(x, y, largura, altura, largura * 0.11, stroke=0, fill=1)
    c.drawImage(img, x + margem, y + topo, ecra_l, ecra_a)
    c.setFillColor(CINZA)
    c.roundRect(x + largura * 0.37, y + altura - topo * 0.62, largura * 0.26, topo * 0.22, topo * 0.11, stroke=0, fill=1)
    c.roundRect(x + largura * 0.34, y + topo * 0.42, largura * 0.32, topo * 0.14, topo * 0.07, stroke=0, fill=1)
    c.restoreState()
    return altura


class Computador(Flowable):
    def __init__(self, largura, chave):
        super().__init__()
        self.width, self.chave = largura, chave
        _, prop = _imagem(ECRAS / f'{chave}_pc.png')
        margem = largura * 0.018
        self.height = (largura * 0.90 - 2 * margem) / prop + 2 * margem + largura * 0.028

    def draw(self):
        computador(self.canv, 0, 0, self.width, self.chave)


class Telemovel(Flowable):
    def __init__(self, largura, ficheiro):
        super().__init__()
        self.width, self.ficheiro = largura, ficheiro
        _, prop = _imagem(ECRAS / ficheiro)
        self.height = (largura * 0.91) / prop + largura * 0.22

    def draw(self):
        telemovel(self.canv, 0, 0, self.width, self.ficheiro)


def simulacao(chave, util):
    pc = [Paragraph('Como se vê no computador e no telemóvel', H1),
          Computador(util, chave),
          Paragraph('No computador: o menu fica recolhido em ícones e abre quando passa o cursor por cima.', LEGENDA),
          Spacer(1, 4 * mm)]
    fones = Table([[Telemovel(52 * mm, f'{chave}_movel.png'), Telemovel(52 * mm, f'{chave}_menu.png')],
                   [Paragraph('No telemóvel: o ecrã inicial.', LEGENDA),
                    Paragraph('No telemóvel: o menu, aberto pelo botão no canto superior.', LEGENDA)]],
                  colWidths=[util / 2, util / 2])
    fones.setStyle(TableStyle([('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    return [KeepTogether(pc), KeepTogether([fones, Spacer(1, 2 * mm), Paragraph(
        'Simulação feita com o próprio sistema, sem registos de nenhuma escola: os números aparecem a zero.', NOTA)])]


# ---------------------------------------------------------------- Peças comuns
def tabela(cabecalho, linhas, larguras):
    dados = [[Paragraph(c, CABECA) for c in cabecalho]]
    dados += [[Paragraph(v, CELULA_B if i == 0 else CELULA) for i, v in enumerate(linha)] for linha in linhas]
    t = Table(dados, colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), AZUL),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, ZEBRA]),
        ('INNERGRID', (0, 0), (-1, -1), 0.4, CINZA),
        ('BOX', (0, 0), (-1, -1), 1.2, AZUL),
        ('LINEBELOW', (0, 0), (-1, 0), 1.2, DOURADO, None, None, None, 2, 1.2),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    return t


def passos(titulo, para_que, lista, nota=None):
    bloco = [Paragraph(titulo, H1), Paragraph(para_que, CORPO)]
    bloco += [Paragraph(f'{n}.&nbsp;&nbsp;{p}', PASSO) for n, p in enumerate(lista, 1)]
    if nota:
        bloco.append(Paragraph(nota, NOTA))
    return KeepTogether(bloco)


def desenhar_qr(c, x, y, lado):
    codigo = qr.QrCodeWidget(URL_ENTRADA, barLevel='M')
    x0, y0, x1, y1 = codigo.getBounds()
    d = Drawing(lado, lado, transform=[lado / (x1 - x0), 0, 0, lado / (y1 - y0), 0, 0])
    d.add(codigo)
    renderPDF.draw(d, c, x, y)


class Qr(Flowable):
    def __init__(self, lado):
        super().__init__()
        self.width = self.height = lado

    def draw(self):
        desenhar_qr(self.canv, 0, 0, self.width)


def menus_de(chave):
    """Menu real do portal, lido do sistema pelo capturar_ecras.js, sem entradas repetidas."""
    vistos, grupos = set(), {}
    for m in json.loads((ECRAS / f'{chave}_menu.json').read_text(encoding='utf-8')):
        if m['id'] in vistos:
            continue
        vistos.add(m['id'])
        grupos.setdefault(m['categoria'], []).append(m)
    return grupos


def escapar(t):
    return t.replace('&', '&amp;')


# ---------------------------------------------------------------- Roteiro rápido (A4)
def roteiro(chave, p, destino):
    def pagina(c, doc):
        largura, altura = A4
        c.saveState()
        if doc.page == 1:
            c.setFillColor(AZUL)
            c.rect(0, altura - 36 * mm, largura, 36 * mm, stroke=0, fill=1)
            c.setFillColor(DOURADO)
            c.rect(0, altura - 37.5 * mm, largura, 1.5 * mm, stroke=0, fill=1)
            c.setFillColor(white)
            c.circle(28 * mm, altura - 18 * mm, 12 * mm, stroke=0, fill=1)
            c.drawImage(str(LOGO), 18 * mm, altura - 28 * mm, 20 * mm, 20 * mm, preserveAspectRatio=True, mask='auto')
            c.setFont('TNR-B', 22)
            c.drawString(46 * mm, altura - 17 * mm, p['titulo'])
            c.setFont('TNR', 13)
            c.drawString(46 * mm, altura - 25 * mm, 'Roteiro rápido do SIGEIMA: para começar no primeiro dia')
        c.setFillColor(TEXTO)
        c.setFont('TNR', 10)
        c.drawString(18 * mm, 10 * mm, URL)
        c.drawRightString(largura - 18 * mm, 10 * mm, f'Página {doc.page}')
        c.restoreState()

    doc = SimpleDocTemplate(str(destino), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm,
                            title=f"SIGEIMA: Roteiro rápido, {p['titulo']}", author='SIGEIMA')
    util = doc.width
    h = [Spacer(1, 26 * mm)]
    entrar = ENTRAR[p['entrar']]
    h.append(passos('Entrar no sistema', f'Abra <b>{URL}</b> no telefone ou no computador, com ligação à Internet.',
                    entrar['passos'], entrar.get('nota')))
    h += simulacao(chave, util)
    for titulo, para_que, lista, nota in p['tarefas']:
        h.append(passos(titulo, para_que, lista, nota))
    h.append(CondPageBreak(70 * mm))
    h.append(Paragraph('Se algo não correr bem', H1))
    h.append(tabela(['Problema', 'O que fazer'], p['problemas'] + [
        ['Tenho outra dúvida', 'Pergunte ao Assistente Virtual, no menu.']], [util * 0.38, util * 0.62]))
    h.append(Spacer(1, 6 * mm))
    fim = Table([[Qr(28 * mm), Paragraph(f'<b>Abrir o SIGEIMA</b><br/>Aponte a câmara do telefone para o código<br/>'
                                         f'ou escreva {URL}', CORPO)]], colWidths=[34 * mm, util - 34 * mm])
    fim.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE')]))
    h.append(KeepTogether(fim))
    h.append(CondPageBreak(60 * mm))
    h.append(Paragraph('Todas as funcionalidades do seu portal', H1))
    for categoria, itens in menus_de(chave).items():
        linhas = [[escapar(m['titulo']), p.get('descricoes', {}).get(m['id']) or DESCRICOES[m['id']]] for m in itens]
        h.append(CondPageBreak(35 * mm))
        h.append(Paragraph(escapar(categoria), estilo('cat', 12, 18, 'TNR-B', AZUL, spaceBefore=8, spaceAfter=3)))
        h.append(tabela(['Menu', 'Para que serve'], linhas, [util * 0.42, util * 0.58]))
    doc.build(h, onFirstPage=pagina, onLaterPages=pagina)


# ---------------------------------------------------------------- Cartaz (A3)
def cartaz(chave, p, destino):
    largura, altura = A3
    c = canvas.Canvas(str(destino), pagesize=A3)
    c.setTitle(f"SIGEIMA: Cartaz, {p['titulo']}")
    c.setAuthor('SIGEIMA')
    margem = 16 * mm

    topo = 62 * mm
    c.setFillColor(AZUL)
    c.rect(0, altura - topo, largura, topo, stroke=0, fill=1)
    c.setFillColor(DOURADO)
    c.rect(0, altura - topo - 3 * mm, largura, 3 * mm, stroke=0, fill=1)
    c.setFillColor(white)
    c.circle(margem + 20 * mm, altura - topo / 2, 20 * mm, stroke=0, fill=1)
    c.drawImage(str(LOGO), margem + 3 * mm, altura - topo / 2 - 17 * mm, 34 * mm, 34 * mm,
                preserveAspectRatio=True, mask='auto')
    x = margem + 48 * mm
    tam = 48
    while pdfmetrics.stringWidth(p['titulo'], 'TNR-B', tam) > largura - x - margem:
        tam -= 2
    c.setFont('TNR-B', tam)
    c.drawString(x, altura - 30 * mm, p['titulo'])
    c.setFont('TNR', 21)
    c.drawString(x, altura - 46 * mm, p['frase'])

    # Simulação: computador ao centro e telemóvel sobreposto à direita
    base_ap = altura - topo - 168 * mm
    computador(c, margem, base_ap + 7 * mm, 242 * mm, chave)
    telemovel(c, largura - margem - 74 * mm, base_ap, 74 * mm, f'{chave}_menu.png')

    # Funcionalidades em duas colunas
    y = base_ap - 9 * mm
    col_l = (largura - 2 * margem - 8 * mm) / 2
    alt = 31 * mm
    t_titulo = estilo('ct', 20, 23, 'TNR-B', AZUL)
    t_texto = estilo('cx', 16, 19)
    for n, (titulo, texto) in enumerate(p['destaques']):
        cx = margem + (n % 2) * (col_l + 8 * mm)
        cy = y - (n // 2 + 1) * (alt + 4 * mm)
        c.setFillColor(ZEBRA)
        c.roundRect(cx, cy, col_l, alt, 4 * mm, stroke=0, fill=1)
        c.setFillColor(AZUL)
        c.roundRect(cx, cy, 2.5 * mm, alt, 1.2 * mm, stroke=0, fill=1)
        pt, px = Paragraph(titulo, t_titulo), Paragraph(texto, t_texto)
        _, ht = pt.wrap(col_l - 11 * mm, alt)
        _, hx = px.wrap(col_l - 11 * mm, alt)
        assert ht + hx <= alt, f'Texto demasiado longo no cartaz {chave}: {titulo}'
        inicio = cy + (alt + ht + hx) / 2
        pt.drawOn(c, cx + 7 * mm, inicio - ht)
        px.drawOn(c, cx + 7 * mm, inicio - ht - hx)

    lado = 44 * mm
    desenhar_qr(c, margem, 10 * mm, lado)
    c.setFillColor(AZUL)
    c.setFont('TNR-B', 24)
    c.drawString(margem + lado + 8 * mm, 40 * mm, p.get('chamada', 'Entre com o seu código'))
    c.setFillColor(TEXTO)
    c.setFont('TNR', 17)
    c.drawString(margem + lado + 8 * mm, 29 * mm, 'Aponte a câmara do telefone para o código, ou escreva:')
    c.setFont('TNR-B', 22)
    c.drawString(margem + lado + 8 * mm, 17 * mm, URL)
    c.showPage()
    c.save()


if __name__ == '__main__':
    for chave, p in PORTAIS.items():
        pasta = SAIDA / p['pasta']
        pasta.mkdir(parents=True, exist_ok=True)
        roteiro(chave, p, pasta / f"Roteiro_rapido_{p['ficheiro']}.pdf")
        cartaz(chave, p, pasta / f"Cartaz_{p['ficheiro']}_A3.pdf")
        print('gerado:', p['ficheiro'])
