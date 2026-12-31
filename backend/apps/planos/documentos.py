"""Word e PDF do plano a partir dos MESMOS blocos (e portanto com o mesmo nome e o mesmo conteúdo).

Formato dos planos-modelo do professor: folha ao alto, cabeçalho em duas colunas, funções didácticas em tabela,
resumo em subsecções com figura ao lado do texto, exemplos em «Dados | Resolução», gabarito e nota ao docente.
Vale para qualquer disciplina, tema e classe.
Word: equações nativas editáveis (OMML). PDF: matemática vertical vectorial (ver matematica_pdf).
"""
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm
from reportlab.platypus import Image, SimpleDocTemplate, Table, TableStyle

from apps.escudo.services.guiao import _campo, _texto

from . import figuras, regras
from .matematica_pdf import ITALICO, NEGRITO, ROMANO, Fluxo

AZUL, TEXTO, CINZA, BORDA = '#1B365D', '#1E293B', '#475569', '#64748B'
LARGURA_UTIL_CM = 18.29                 # carta ao alto com margens de 1,65 cm, como nos modelos
CORPO, PEQUENO = 9.5, 8.5
COLUNAS_CM = [1.65, 2.41, 2.92, 2.41, 3.94, 3.17, 2.16]
EXEMPLO_CM = [5.2, 13.09]
FIGURA_CM = 8.6
CABE_NA_CAIXA = 1300                    # texto que ainda cabe ao lado de uma figura


def blocos(dados):
    """dados = instantâneo da versão. Devolve [(tipo, ...)] pela ordem obrigatória do modelo."""
    cab, c = dados['cabecalho'], dados['conteudo']
    classe = f"{cab['disciplina']} — {cab['classe']}" + (f", turma {cab['turma']}" if cab.get('turma') else '')
    if cab.get('turmas'):       # o mesmo plano para várias turmas: «Turma(s): 1, 3, 4 e 6»
        classe += f", turma(s) {cab['turmas']}"
    campos = [('Escola', cab['escola']), ('Data', cab['data']), ('Disciplina / Classe', classe),
              ('Lição n.º', cab['licao'] or 'Não aplicável'), (cab.get('rotulo_professor') or 'Professor', cab['professor']),
              ('Duração', f"{cab['duracao']} minutos"), ('Tema', cab['tema']), ('Tipo de aula', cab['tipo_aula']),
              ('Objectivo geral', cab['objectivos']), ('Meios / Recursos', cab['meios'])]
    b = [('titulo', 'Plano de Aula'), ('subtitulo', cab['tema']),
         ('cabecalho', linhas_de_campos([x for x in campos if str(x[1] or '').strip()]))]     # o vazio não aparece
    if str(cab.get('pre_requisitos') or '').strip():
        b.append(('requisitos', cab['pre_requisitos']))

    inicio, linhas = 0, []
    for m in c['momentos']:
        linhas.append([f"{inicio}–{inicio + m['tempo']} min", m['funcao']] + [m[k] for k, _ in regras.COLUNAS_MOMENTO])
        inicio += m['tempo']
    b.append(('momentos', ['Tempo', 'Funções Didácticas'] + [r for _, r in regras.COLUNAS_MOMENTO], linhas))

    titulos = dict(regras.SECCOES)
    calculo = cab['tipo_plano'] == 'A'
    chaves = dados.get('figuras') or figuras.escolher(cab['disciplina'], cab['tema'], cab['unidade'])

    b.append(('h', titulos['resumo']))
    b += _resumo(c['resumo'], chaves, cab['tema'], c.get('objectivos_especificos') or [])

    b.append(('h', titulos['exemplos'] if calculo else cab['rotulo_exemplos']))
    for i, e in enumerate(c['exemplos'], 1):
        marca = ' (problema do quotidiano)' if e.get('quotidiano') else ''
        b.append(('sub', f"Exemplo {i}{marca}: {e['titulo']}"))
        b.append(('tabela', ['Dados', 'Fórmula e resolução' if calculo else 'Análise'],
                  [[e['dados'], e['resolucao']]], EXEMPLO_CM))

    b.append(('h', titulos['pratica']))
    for i, item in enumerate(c['pratica'], 1):
        b += _item(f'• P{i}.', item)
    for i, item in enumerate(c.get('problemas') or [], len(c['pratica']) + 1):
        b += _item(f'• P{i} (problema do quotidiano):', item)

    b.append(('h', 'Desafio STEM' if calculo else titulos['desafio']))
    b += texto_em_blocos(c['desafio'])
    b.append(('h', titulos['bilhete']))
    for i, item in enumerate(c['bilhete'], 1):
        b += _item(f'• Questão {i}:', item)
    for chave in ('tpc', 'gabarito'):
        b.append(('h', titulos[chave]))
        b += texto_em_blocos(c[chave])
    b.append(('h', titulos['nota_metodologica']))
    b += [('nota', x[1]) if x[0] in ('p', 'preso') else x for x in texto_em_blocos(c['nota_metodologica'])]
    return b


def _resumo(texto, chaves, tema, ramos):
    """Cada subsecção («## título») leva uma figura ao lado do seu texto; as figuras que sobram vêm no fim."""
    intro, partes = [], []
    for x in texto_em_blocos(texto):
        if x[0] == 'sub':
            partes.append((x, []))
        elif partes:
            partes[-1][1].append(x)
        else:
            intro.append(x)
    saida, n = intro, 0
    for titulo, corpo in partes:
        saida.append(titulo)
        if n >= len(chaves):
            saida += corpo
            continue
        corte = next((i for i, x in enumerate(corpo) if x[0] == 'tabela'), len(corpo))     # quadros vão por baixo
        cabe = sum(len(x[1]) for x in corpo[:corte]) <= CABE_NA_CAIXA
        saida.append(('figura', n + 1, chaves[n], tema, ramos, corpo[:corte] if cabe else []))
        saida += corpo[corte:] if cabe else corpo
        n += 1
    return saida + [('figura', i + 1, chaves[i], tema, ramos, []) for i in range(n, len(chaves))]


def _item(rotulo, texto):
    """Exercício ou questão: rótulo a azul seguido do enunciado."""
    partes = texto_em_blocos(texto)
    if partes and partes[0][0] in ('p', 'preso'):
        return [('item', rotulo, partes[0][1])] + partes[1:]
    return [('item', rotulo, '')] + partes


def _numerar(objectivos):
    """Os objectivos específicos, um por linha e numerados."""
    if isinstance(objectivos, str):
        objectivos = objectivos.split('\n')
    linhas = [re.sub(r'^\s*(?:\d{1,2}[.)]|[-•])\s+', '', str(l)).strip() for l in objectivos or []]
    return '\n'.join(f'{i}. {l}' for i, l in enumerate([l for l in linhas if l], 1))


def linhas_de_campos(itens):
    """Cabeçalho em duas colunas; o que sobra ocupa a linha toda."""
    return [(itens[i], itens[i + 1] if i + 1 < len(itens) else None) for i in range(0, len(itens), 2)]


def texto_em_blocos(texto):
    """Linhas normais, «## subtítulo», $$equação$$, quadros «| a | b |» (ex.: quadro de sinais) e caixas «::: … :::»."""
    saida, quadro, caixa = [], [], None
    partes = []
    for troco in re.split(r'(\$\$.+?\$\$)', str(texto or ''), flags=re.S):
        partes += [troco] if troco.startswith('$$') else troco.split('\n')

    def fechar_quadro():
        if not quadro:
            return
        linhas = [l for l in quadro if not all(re.fullmatch(r':?-{2,}:?', c or '--') for c in l)]
        if not linhas:          # quadro só com o separador: não há nada a desenhar
            quadro.clear()
            return
        n = max(len(l) for l in linhas)
        linhas = [l + [''] * (n - len(l)) for l in linhas]
        saida.append(('tabela', linhas[0], linhas[1:], [LARGURA_UTIL_CM / n] * n))
        quadro.clear()

    for linha in partes:
        s = linha.strip()
        if caixa is not None:
            if s == ':::':
                saida.append(('caixa', '\n'.join(caixa)))
                caixa = None
            else:
                caixa.append(s)
            continue
        if s.startswith('|') and s.endswith('|'):
            # o separador de colunas não parte um |x| que esteja dentro de $…$
            guardado = re.sub(r'\$[^$]+\$', lambda m: m.group(0).replace('|', '\0'), s[1:-1])
            quadro.append([c.strip().replace('\0', '|') for c in guardado.split('|')])
            continue
        fechar_quadro()
        if s.startswith(':::'):
            caixa = [s[3:].strip()] if s[3:].strip() else []
        elif s.startswith('## '):
            saida.append(('sub', s[3:].strip()))
        elif s.startswith('$$') and s.endswith('$$') and len(s) > 4:
            saida.append(('eq', s[2:-2].strip()))
        elif s:
            saida.append(('preso' if s.endswith(':') else 'p', s))
    fechar_quadro()
    if caixa:
        saida.append(('caixa', '\n'.join(caixa)))
    return saida


def _curto(linhas):
    return all(len(str(v)) <= 40 for linha in linhas for v in linha)


def rodape_de(cab):
    tema = cab['tema'] if len(cab['tema']) <= 60 else cab['tema'][:59] + '…'
    return f"{cab['disciplina']} — {cab['classe']}  |  {tema}  |  Página "


# ------------------------------------------------------------------------------------------------- PDF
def _f(texto, tam=CORPO, fonte=ROMANO, cor=TEXTO, **extra):
    return Fluxo(texto, tam, fonte, cor=colors.HexColor(cor), **extra)


def _fluxos(lista, largura_cm, tam, centrar=False):
    """Blocos dentro de uma célula (inclui quadros, como o quadro de sinais de um exemplo)."""
    saida = []
    for b in lista:
        if b[0] == 'eq':
            saida.append(_f(f'$${b[1]}$$', tam + 0.5, centrar=True))
        elif b[0] == 'tabela':
            saida.append(_quadro_pdf(b, largura_cm - 0.3, tam - 0.5))
        elif b[0] == 'sub':
            saida.append(_f(b[1], tam, NEGRITO, AZUL))
        else:
            saida.append(_f(b[1], tam, centrar=centrar, depois=1))
    return saida or [_f('', tam)]


def _grelha(extra=()):
    return TableStyle([('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(BORDA)), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                       ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3), *extra])


def _quadro_pdf(b, largura_cm, tam):
    _, cab, linhas, larguras = b
    larguras = [w * largura_cm / sum(larguras) for w in larguras]
    centrar = _curto(linhas)
    corpo = [[_f(c, tam, NEGRITO, AZUL, centrar=True) for c in cab]]
    corpo += [[_fluxos(texto_em_blocos(c), w, tam, centrar) for c, w in zip(l, larguras)] for l in linhas]
    t = Table(corpo, colWidths=[w * cm for w in larguras], repeatRows=1, splitInRow=1)
    t.setStyle(_grelha())
    return t


def contar_paginas(pdf):
    return len(re.findall(rb'/Type\s*/Page\b', pdf))


def gerar_pdf(dados, logo):
    cab_dados = dados['cabecalho']
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, leftMargin=1.65 * cm, rightMargin=1.65 * cm, topMargin=1.4 * cm,
                            bottomMargin=1.4 * cm, title=cab_dados['tema'], author=cab_dados['professor'])
    total = LARGURA_UTIL_CM * cm
    el = [Image(io.BytesIO(logo), width=1.4 * cm, height=1.4 * cm)] if logo else []

    def espaco(pontos=4):
        el.append(_f('', 1, depois=pontos))

    for b in blocos(dados):
        tipo = b[0]
        if tipo == 'titulo':
            el.append(_f(b[1], 17, NEGRITO, AZUL, centrar=True, preso=True))
        elif tipo == 'subtitulo':
            el.append(_f(b[1], 12.5, NEGRITO, CINZA, centrar=True, depois=8, preso=True))
        elif tipo == 'cabecalho':
            corpo, unir = [], []
            for n, par in enumerate(b[1]):
                celulas = [_f(('\n' if str(x[1]).startswith('1. ') else '') + str(x[1]), 9, rotulo=f'{x[0]}:') for x in par if x]
                if len(celulas) == 1:
                    celulas.append('')
                    unir.append(('SPAN', (0, n), (1, n)))
                corpo.append(celulas)
            t = Table(corpo, colWidths=[total / 2] * 2, splitInRow=1)
            t.setStyle(_grelha(unir))
            el.append(t)
            espaco()
        elif tipo == 'requisitos':
            el.append(_f(b[1], rotulo='Pré-requisitos:', depois=6))
        elif tipo == 'momentos':
            _, cab, linhas = b
            larguras = [w * LARGURA_UTIL_CM / sum(COLUNAS_CM) for w in COLUNAS_CM]
            corpo = [[_f(c, PEQUENO, NEGRITO, AZUL, centrar=True) for c in cab]]
            for l in linhas:
                corpo.append([_f(l[0], PEQUENO, NEGRITO, AZUL), _f(l[1], PEQUENO, NEGRITO, AZUL)]
                             + [_fluxos(texto_em_blocos(v), w, PEQUENO) for v, w in zip(l[2:], larguras[2:])])
            t = Table(corpo, colWidths=[w * cm for w in larguras], repeatRows=1, splitInRow=1)
            t.setStyle(_grelha())
            el.append(t)
        elif tipo == 'h':
            el.append(_f(b[1], 13.5, NEGRITO, AZUL, antes=10, depois=4, preso=True))
        elif tipo == 'sub':
            el.append(_f(b[1], 11, NEGRITO, AZUL, antes=6, depois=3, preso=True))
        elif tipo in ('p', 'preso'):
            el.append(_f(b[1], depois=3, preso=tipo == 'preso'))
        elif tipo == 'item':
            el.append(_f(b[2], rotulo=b[1], depois=4))
        elif tipo == 'nota':
            el.append(_f(b[1], PEQUENO, ITALICO, CINZA, depois=2))
        elif tipo == 'eq':
            el.append(_f(f'$${b[1]}$$', 10.5, centrar=True, depois=3))
        elif tipo == 'caixa':
            t = Table([[_f(b[1])]], colWidths=[total])
            t.setStyle(_grelha([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F1F5F9'))]))
            el.append(t)
            espaco()
        elif tipo == 'figura':
            _, n, chave, tema, ramos, corpo = b
            titulo, detalhes, desenho = figuras.figura(chave, tema, ramos, largura=(FIGURA_CM - 0.4) * cm)
            legenda = f'Fig. {n} — {titulo}' + (': ' + ' '.join(detalhes[:2]) if corpo else '')
            esquerda = [desenho, _f(legenda, 8, ITALICO, CINZA, centrar=True, antes=3)]
            if corpo:
                direita = _fluxos(corpo, LARGURA_UTIL_CM - FIGURA_CM, CORPO)
            else:
                direita = [_f(titulo, CORPO, NEGRITO, AZUL, depois=3)] + [_f(f'• {x}', depois=2) for x in detalhes]
            t = Table([[esquerda, direita]], colWidths=[FIGURA_CM * cm, total - FIGURA_CM * cm], splitInRow=1)
            t.setStyle(_grelha())
            el.append(t)
            espaco()
        else:
            el.append(_quadro_pdf(b, LARGURA_UTIL_CM, CORPO - 0.5))
            espaco()

    texto_rodape = rodape_de(cab_dados)

    def rodape(c, d):
        c.setFont(ROMANO, 9)
        c.setFillColor(colors.HexColor(CINZA))
        c.drawRightString(letter[0] - 1.65 * cm, 0.8 * cm, f'{texto_rodape}{d.page}')

    doc.build(el, onFirstPage=rodape, onLaterPages=rodape)
    return buffer.getvalue()


# ------------------------------------------------------------------------------------------------ Word
def _rgb(cor):
    return tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5))


def _escrever(p, texto, tam=CORPO, negrito=False, italico=None, cor=TEXTO, centrar=False, rotulo='', depois=2):
    p.paragraph_format.space_after = Pt(depois)
    if centrar:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if rotulo:
        _texto(p, f'{rotulo} ', tam, negrito=True, cor=_rgb(AZUL))
    _texto(p, texto, tam, negrito=negrito, italico=italico, cor=_rgb(cor))
    return p


def _bordas(tabela):
    bordas = OxmlElement('w:tblBorders')
    for lado in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        e = OxmlElement(f'w:{lado}')
        e.set(qn('w:val'), 'single')
        e.set(qn('w:sz'), '4')
        e.set(qn('w:color'), BORDA[1:])
        bordas.append(e)
    # a ordem dos elementos de tblPr é obrigatória no formato do Word
    tabela._tbl.tblPr.insert_element_before(bordas, 'w:shd', 'w:tblLayout', 'w:tblCellMar', 'w:tblLook')


def _sombrear(celula, cor):
    s = OxmlElement('w:shd')
    s.set(qn('w:val'), 'clear')
    s.set(qn('w:fill'), cor)
    celula._tc.get_or_add_tcPr().append(s)


def _na_celula(celula, lista, largura_cm, tam, centrar=False):
    """Blocos dentro de uma célula (inclui quadros dentro da resolução de um exemplo)."""
    livre = celula.paragraphs[0]

    def paragrafo():
        nonlocal livre
        p, livre = livre if livre is not None else celula.add_paragraph(), None
        return p

    for b in lista:
        if b[0] == 'eq':
            _escrever(paragrafo(), f'${b[1]}$', tam, centrar=True)
        elif b[0] == 'tabela':
            livre = None
            celula.width = Cm(largura_cm)
            _quadro_word(celula, b, largura_cm - 0.4, tam - 0.5)
        elif b[0] == 'sub':
            _escrever(paragrafo(), b[1], tam, negrito=True, cor=AZUL)
        else:
            _escrever(paragrafo(), b[1], tam, centrar=centrar)


def _linhas_inteiras(tabela, linhas):
    for i, linha in enumerate(linhas):
        if max(len(str(v)) for v in linha) < 500:          # linhas curtas não se partem entre páginas
            tabela.rows[i]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
    tabela.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    for celula in tabela.rows[0].cells:                    # o cabeçalho nunca fica sozinho no fim da página
        for p in celula.paragraphs:
            p.paragraph_format.keep_with_next = True


def _quadro_word(onde, b, largura_cm, tam):
    """`onde` é o documento ou uma célula."""
    _, cab, linhas, larguras = b
    larguras = [w * largura_cm / sum(larguras) for w in larguras]
    centrar = _curto(linhas)
    t = onde.add_table(rows=len(linhas) + 1, cols=len(cab))
    t.style = 'Table Grid'
    _bordas(t)
    for i, linha in enumerate([cab] + linhas):
        for j, valor in enumerate(linha):
            celula = t.rows[i].cells[j]
            celula.width = Cm(larguras[j])
            if i == 0:
                _escrever(celula.paragraphs[0], valor, tam, negrito=True, cor=AZUL, centrar=True)
            else:
                _na_celula(celula, texto_em_blocos(valor), larguras[j], tam, centrar)
    _linhas_inteiras(t, [cab] + linhas)
    return t


def gerar_docx(dados, logo):
    cab_dados = dados['cabecalho']
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.59), Cm(27.94)
    sec.left_margin = sec.right_margin = Cm(1.65)
    sec.top_margin = sec.bottom_margin = Cm(1.4)
    normal = doc.styles['Normal']
    normal.font.name, normal.font.size = 'Times New Roman', Pt(CORPO)
    normal.element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    doc.core_properties.author = cab_dados['professor']
    doc.core_properties.title = cab_dados['tema']
    rodape = sec.footer.paragraphs[0]
    rodape.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _texto(rodape, rodape_de(cab_dados), 9, cor=_rgb(CINZA))
    _campo(rodape, 'PAGE')
    if logo:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(io.BytesIO(logo), width=Cm(1.4))

    def paragrafo(texto, tam=CORPO, preso=False, antes=0, depois=4, **extra):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(antes)
        p.paragraph_format.keep_with_next = preso
        return _escrever(p, texto, tam, depois=depois, **extra)

    def caixa_de_figura(n, chave, tema, ramos, corpo):
        titulo, detalhes, desenho = figuras.figura(chave, tema, ramos)
        t = doc.add_table(rows=1, cols=2)
        t.style = 'Table Grid'
        _bordas(t)
        esquerda, direita = t.rows[0].cells
        esquerda.width, direita.width = Cm(FIGURA_CM), Cm(LARGURA_UTIL_CM - FIGURA_CM)
        p = esquerda.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(io.BytesIO(figuras.png(desenho)), width=Cm(FIGURA_CM - 0.5))
        legenda = f'Fig. {n} — {titulo}' + (': ' + ' '.join(detalhes[:2]) if corpo else '')
        _escrever(esquerda.add_paragraph(), legenda, 8, italico=True, cor=CINZA, centrar=True)
        if corpo:
            _na_celula(direita, corpo, LARGURA_UTIL_CM - FIGURA_CM, CORPO)
        else:
            _na_celula(direita, [('sub', titulo)] + [('p', f'• {x}') for x in detalhes], LARGURA_UTIL_CM - FIGURA_CM, CORPO)

    def separador():
        paragrafo('', 2, depois=0)

    for b in blocos(dados):
        tipo = b[0]
        if tipo == 'titulo':
            paragrafo(b[1], 17, preso=True, depois=2, negrito=True, cor=AZUL, centrar=True)
        elif tipo == 'subtitulo':
            paragrafo(b[1], 12.5, preso=True, depois=8, negrito=True, cor=CINZA, centrar=True)
        elif tipo == 'cabecalho':
            t = doc.add_table(rows=len(b[1]), cols=2)
            t.style = 'Table Grid'
            _bordas(t)
            for i, par in enumerate(b[1]):
                celulas = t.rows[i].cells
                for celula in celulas:
                    celula.width = Cm(LARGURA_UTIL_CM / 2)
                if not par[1]:
                    celulas = [celulas[0].merge(celulas[1])]
                for celula, (rotulo, valor) in zip(celulas, [x for x in par if x]):
                    valor = ('\n' if str(valor).startswith('1. ') else '') + str(valor)
                    _escrever(celula.paragraphs[0], valor, 9, rotulo=f'{rotulo}:')
            separador()
        elif tipo == 'requisitos':
            paragrafo(b[1], rotulo='Pré-requisitos:', depois=6)
        elif tipo == 'momentos':
            _, cab, linhas = b
            larguras = [w * LARGURA_UTIL_CM / sum(COLUNAS_CM) for w in COLUNAS_CM]
            t = doc.add_table(rows=len(linhas) + 1, cols=len(cab))
            t.style = 'Table Grid'
            _bordas(t)
            for i, linha in enumerate([cab] + linhas):
                for j, valor in enumerate(linha):
                    celula = t.rows[i].cells[j]
                    celula.width = Cm(larguras[j])
                    if i == 0:
                        _escrever(celula.paragraphs[0], valor, PEQUENO, negrito=True, cor=AZUL, centrar=True)
                    elif j < 2:
                        _escrever(celula.paragraphs[0], valor, PEQUENO, negrito=True, cor=AZUL)
                    else:
                        _na_celula(celula, texto_em_blocos(valor), larguras[j], PEQUENO)
            _linhas_inteiras(t, [cab] + linhas)
        elif tipo == 'h':
            paragrafo(b[1], 13.5, preso=True, antes=10, negrito=True, cor=AZUL)
        elif tipo == 'sub':
            paragrafo(b[1], 11, preso=True, antes=6, depois=3, negrito=True, cor=AZUL)
        elif tipo in ('p', 'preso'):
            paragrafo(b[1], preso=tipo == 'preso', depois=3)
        elif tipo == 'item':
            paragrafo(b[2], rotulo=b[1])
        elif tipo == 'nota':
            paragrafo(b[1], PEQUENO, italico=True, cor=CINZA, depois=2)
        elif tipo == 'eq':
            paragrafo(f'${b[1]}$', 10.5, centrar=True, depois=3)
        elif tipo == 'caixa':
            t = doc.add_table(rows=1, cols=1)
            t.style = 'Table Grid'
            _bordas(t)
            t.rows[0].cells[0].width = Cm(LARGURA_UTIL_CM)
            _escrever(t.rows[0].cells[0].paragraphs[0], b[1])
            _sombrear(t.rows[0].cells[0], 'F1F5F9')
            separador()
        elif tipo == 'figura':
            caixa_de_figura(*b[1:])
            separador()
        else:
            _quadro_word(doc, b, LARGURA_UTIL_CM, CORPO - 0.5)
            separador()
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
