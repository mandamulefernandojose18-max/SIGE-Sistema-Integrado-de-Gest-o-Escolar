# -*- coding: utf-8 -*-
"""Documentação completa do sistema em PDF e Word, a partir de docs/DOCUMENTACAO_COMPLETA_DO_SISTEMA.md.

Uso:  backend\\venv\\Scripts\\python.exe docs\\manuais\\gerar_documentacao.py
"""
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

import manifesto
from conteudo_portais import DESCRICOES
from gerar_material import AZUL, CINZA, DOURADO, TEXTO, ZEBRA, estilo  # também regista a Times New Roman

RAIZ = Path(__file__).resolve().parents[2]
ORIGEM = RAIZ / 'docs' / 'DOCUMENTACAO_COMPLETA_DO_SISTEMA.md'
SAIDA = RAIZ / 'backend' / 'material_portais' / 'documentacao'
VERSAO = json.loads((RAIZ / 'frontend' / 'version.json').read_text(encoding='utf-8'))['version']
TITULO = 'Documentação Completa do Sistema'
RESERVADO = 'Reservado ao Super Administrador: contém detalhes técnicos e de segurança. Rever antes de entregar a terceiros.'
# Símbolos que a Times New Roman não desenha (emojis e afins).
SEM_GLIFO = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]')


def limpar(texto):
    texto = SEM_GLIFO.sub('', texto)
    texto = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', texto)         # caracteres de controlo (o Word recusa-os)
    texto = re.sub(r'\b127(\.\d{1,3}){3}\b', 'localhost', texto)                      # nunca publicar endereços IP
    texto = re.sub(r'\[([^\]]+)\]\((?!https?://)[^)]*\)', r'\1', texto)   # ligações internas ficam só o texto
    return re.sub(r'\[([^\]]+)\]\((https?://[^)]*)\)', r'\1 (\2)', texto)


def blocos(md):
    """Divide o Markdown em (tipo, conteúdo): h1-h4, p, li, num, tabela, codigo."""
    linhas = md.split('\n')
    i = 0
    while i < len(linhas):
        bruta = linhas[i]
        linha = bruta.strip()
        if linha.startswith('```'):
            codigo = []
            i += 1
            while i < len(linhas) and not linhas[i].strip().startswith('```'):
                codigo.append(linhas[i])
                i += 1
            yield 'codigo', '\n'.join(codigo)
        elif linha.startswith('|'):
            tab = []
            while i < len(linhas) and linhas[i].strip().startswith('|'):
                celulas = [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', linhas[i].strip().strip('|'))]
                if not all(re.fullmatch(r':?-{2,}:?', c) for c in celulas):
                    tab.append(celulas)
                i += 1
            n = max(map(len, tab))
            yield 'tabela', [t + [''] * (n - len(t)) for t in tab]
            continue
        elif m := re.match(r'(#{1,6})\s+(.*)', linha):
            yield f'h{min(len(m[1]), 4)}', m[2]
        elif m := re.match(r'(\s*)[-*+]\s+(.*)', bruta):
            yield 'li', (len(m[1]) // 2, m[2])
        elif m := re.match(r'(\s*)(\d+)[.)]\s+(.*)', bruta):
            yield 'num', (len(m[1]) // 2, m[2], m[3])
        elif linha and not re.fullmatch(r'[-*_]{3,}', linha):
            yield 'p', linha.lstrip('> ').strip()
        i += 1


PARTES = re.compile(r'(\*\*.+?\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*\*(?![\w*]))')


def pedacos(texto):
    """(texto, negrito, itálico, código) para cada troço da linha."""
    for p in PARTES.split(texto):
        if not p:
            continue
        if p.startswith('**'):
            yield p[2:-2].replace('`', ''), True, False, False
        elif p.startswith('`'):
            yield p[1:-1], False, False, True
        elif p.startswith('*') and len(p) > 2 and p.endswith('*'):
            yield p[1:-1], False, True, False
        else:
            yield p, False, False, False


def marcacao(texto):
    saida = []
    for t, b, it, _ in pedacos(texto):
        t = t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        t = f'<b>{t}</b>' if b else t
        saida.append(f'<i>{t}</i>' if it else t)
    return ''.join(saida)


# ---------------------------------------------------------------- PDF
def gerar_pdf(md, destino):
    largura, altura = A4

    def rodape(c, doc):
        c.saveState()
        c.setFillColor(TEXTO)
        c.setFont('TNR', 10)
        c.drawString(18 * mm, 10 * mm, f'SIGEIMA · {TITULO} · versão {VERSAO} · Reservado')
        c.drawRightString(largura - 18 * mm, 10 * mm, f'Página {doc.page}')
        c.restoreState()

    doc = SimpleDocTemplate(str(destino), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title=f'SIGEIMA: {TITULO}', author='SIGEIMA')
    util = doc.width
    corpo = estilo('dc', spaceAfter=5)
    titulos = {f'h{n}': estilo(f'dh{n}', t, t + 5, 'TNR-B', AZUL, spaceBefore=10, spaceAfter=6, keepWithNext=1)
               for n, t in ((1, 18), (2, 16), (3, 14), (4, 12))}
    h = [Spacer(1, 70 * mm),
         Paragraph('SIGEIMA', estilo('c1', 40, 46, 'TNR-B', AZUL, alignment=1)),
         Paragraph(TITULO, estilo('c2', 20, 28, 'TNR-B', alignment=1)),
         Paragraph(f'Sistema Informático de Gestão Escolar Integrada e Monitoria Académica · versão {VERSAO}', estilo('c3', alignment=1)),
         Spacer(1, 20 * mm), Paragraph(RESERVADO, estilo('c4', fonte='TNR-I', alignment=1)), PageBreak()]
    for tipo, dado in blocos(md):
        if tipo.startswith('h'):
            h.append(Paragraph(marcacao(dado), titulos[tipo]))
        elif tipo == 'p':
            h.append(Paragraph(marcacao(dado), corpo))
        elif tipo in ('li', 'num'):
            nivel, *resto = dado
            marca = '•' if tipo == 'li' else f'{resto[0]}.'
            recuo = 16 + 16 * nivel
            h.append(Paragraph(f'{marca}&nbsp;&nbsp;{marcacao(resto[-1])}',
                               estilo('li', leftIndent=recuo, firstLineIndent=-12, spaceAfter=2)))
        elif tipo == 'codigo':
            h.append(Preformatted(dado, estilo('cod', 8, 10, 'Courier', leftIndent=6, spaceAfter=6),
                                  maxLineLength=100))
        else:
            n = len(dado[0])
            tam = 12 if n <= 3 else 10 if n <= 5 else 8
            pesos = [max(6, min(45, max(len(linha[c]) for linha in dado))) for c in range(n)]
            larguras = [util * p / sum(pesos) for p in pesos]
            normal = estilo('tc', tam, tam + 3, splitLongWords=1)
            cabeca = estilo('th', tam, tam + 3, 'TNR-B', white, alignment=1)
            t = Table([[Paragraph(marcacao(v), cabeca if i == 0 else normal) for v in linha]
                       for i, linha in enumerate(dado)], colWidths=larguras, repeatRows=1, splitInRow=1)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), AZUL), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, ZEBRA]), ('INNERGRID', (0, 0), (-1, -1), 0.4, CINZA),
                ('BOX', (0, 0), (-1, -1), 1.2, AZUL), ('LINEBELOW', (0, 0), (-1, 0), 1.5, DOURADO),
                ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3)]))
            h += [t, Spacer(1, 6)]
    doc.build(h, onLaterPages=rodape)


# ---------------------------------------------------------------- Word
def gerar_docx(md, destino):
    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(18)
    for nome, tam in (('Normal', 12), ('Title', 20), ('Heading 1', 18), ('Heading 2', 16), ('Heading 3', 14),
                      ('Heading 4', 12), ('List Bullet', 12), ('List Bullet 2', 12), ('List Bullet 3', 12)):
        s = d.styles[nome]
        s.font.name, s.font.size = 'Times New Roman', Pt(tam)
        rpr = s.element.get_or_add_rPr()
        fontes = rpr.find(qn('w:rFonts'))
        if fontes is None:
            fontes = OxmlElement('w:rFonts')
            rpr.append(fontes)
        for a in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
            fontes.set(qn(a), 'Times New Roman')
        for a in ('w:asciiTheme', 'w:hAnsiTheme', 'w:cstheme', 'w:eastAsiaTheme'):
            fontes.attrib.pop(qn(a), None)

    def escrever(par, texto, tam=None):
        for t, b, it, cod in pedacos(texto):
            r = par.add_run(t)
            r.bold, r.italic = b or None, it or None
            if cod:
                r.font.name = 'Consolas'
            if tam:
                r.font.size = Pt(tam)

    for texto, estilo_w in (('SIGEIMA', 'Title'), (TITULO, 'Title'),
                            (f'Sistema Informático de Gestão Escolar Integrada e Monitoria Académica · versão {VERSAO}', 'Normal'), (RESERVADO, 'Normal')):
        d.add_paragraph(texto, style=estilo_w).alignment = WD_ALIGN_PARAGRAPH.CENTER
    d.add_page_break()
    for tipo, dado in blocos(md):
        if tipo.startswith('h'):
            escrever(d.add_heading(level=int(tipo[1])), dado)
        elif tipo == 'p':
            escrever(d.add_paragraph(), dado)
        elif tipo == 'li':
            nivel, texto = dado
            escrever(d.add_paragraph(style=['List Bullet', 'List Bullet 2', 'List Bullet 3'][min(nivel, 2)]), texto)
        elif tipo == 'num':
            nivel, numero, texto = dado
            par = d.add_paragraph()
            par.paragraph_format.left_indent = Mm(6 + 6 * nivel)
            escrever(par, f'{numero}. {texto}')
        elif tipo == 'codigo':
            r = d.add_paragraph().add_run(dado)
            r.font.name, r.font.size = 'Consolas', Pt(8)
        else:
            n = len(dado[0])
            t = d.add_table(rows=len(dado), cols=n, style='Light Grid Accent 1')
            tam = 12 if n <= 3 else 10 if n <= 5 else 8
            for i, (linha, celulas) in enumerate(zip(dado, (r.cells for r in t.rows))):
                for valor, celula in zip(linha, celulas):
                    escrever(celula.paragraphs[0], valor, tam)
                    if i == 0:
                        celula.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            marca = OxmlElement('w:tblHeader')   # repete o cabeçalho em cada página
            t.rows[0]._tr.get_or_add_trPr().append(marca)
            d.add_paragraph()
    rod = sec.footer.paragraphs[0]
    rod.text = f'SIGEIMA · {TITULO} · versão {VERSAO} · Reservado'
    rod.runs[0].font.color.rgb = RGBColor(0x11, 0x18, 0x27)
    rod.runs[0].font.size = Pt(10)
    d.save(destino)


def anexo_paginas():
    """Anexo tirado dos menus reais: nenhuma página fica de fora da documentação."""
    nomes = {'painel-superadmin': 'Super Administrador', 'painel-escola': 'Gestão da Escola', 'painel-direcao': 'Direcção',
             'painel-pedagogico': 'Pedagógico', 'painel-secretaria': 'Secretaria', 'painel-professor': 'Professor',
             'painel-aluno': 'Aluno e Encarregado', 'painel-financeiro': 'Financeiro'}
    saida = ['', '## Anexo: páginas de cada portal', '']
    for painel, paginas in manifesto.menus().items():
        saida += [f'### Portal: {nomes.get(painel, painel)}', '', '| Página | Para que serve |', '|---|---|']
        saida += [f'| {titulo} | {DESCRICOES.get(i, "")} |' for i, titulo in paginas] + ['']
    return '\n'.join(saida)


if __name__ == '__main__':
    SAIDA.mkdir(parents=True, exist_ok=True)
    md = limpar(ORIGEM.read_text(encoding='utf-8').replace('\r\n', '\n') + anexo_paginas())
    gerar_pdf(md, SAIDA / 'Documentacao_SIGEIMA.pdf')
    gerar_docx(md, SAIDA / 'Documentacao_SIGEIMA.docx')
    print('Documentação gerada em', SAIDA)
