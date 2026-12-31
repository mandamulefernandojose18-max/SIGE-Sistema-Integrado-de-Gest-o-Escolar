"""Figuras explicativas do plano, escolhidas pelo tema e pela disciplina e desenhadas pelo próprio sistema.

Cada figura é um desenho vectorial (ReportLab) com título e explicação dos pormenores; para o Word o mesmo
desenho é convertido em imagem. Nada é inventado: os gráficos são exemplos ilustrativos calculados e o mapa de
conceitos (quando o tema não tem figura própria) usa só o que o professor escreveu.
Os textos dentro dos desenhos usam apenas caracteres das fontes base do PDF (sem «−», «≥» ou letras gregas).
"""
import math
import re
import unicodedata

import pymupdf
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, PolyLine, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth

LARGURA, ALTURA = 340, 210                      # pontos (cerca de 12 cm x 7,4 cm)
AZUL = colors.HexColor('#1E3A8A')
OURO = colors.HexColor('#C9A227')
CLARO = colors.HexColor('#DBEAFE')
CINZA = colors.HexColor('#64748B')
VERMELHO = colors.HexColor('#B91C1C')
FONTE = 'Times-Roman'


def _texto(d, x, y, texto, tamanho=10, cor=colors.black, ancora='middle', negrito=False):
    d.add(String(x, y, texto, fontName='Times-Bold' if negrito else FONTE, fontSize=tamanho, fillColor=cor, textAnchor=ancora))


def _seta(d, x1, y1, x2, y2, cor=colors.black, espessura=1):
    d.add(Line(x1, y1, x2, y2, strokeColor=cor, strokeWidth=espessura))
    ang = math.atan2(y2 - y1, x2 - x1)
    d.add(Polygon([x2, y2, x2 - 7 * math.cos(ang - 0.4), y2 - 7 * math.sin(ang - 0.4),
                   x2 - 7 * math.cos(ang + 0.4), y2 - 7 * math.sin(ang + 0.4)], fillColor=cor, strokeColor=cor))


def _ponto(d, x, y, cor=VERMELHO, aberto=False):
    d.add(Circle(x, y, 3.5, fillColor=colors.white if aberto else cor, strokeColor=cor, strokeWidth=1.4))


# ---------------------------------------------------------------------------------------------- gráficos
def _eixos(d, xmin, xmax, ymin, ymax, rx='x', ry='y'):
    esq, baixo, larg, alt = 24, 16, LARGURA - 48, ALTURA - 34

    def px(x):
        return esq + (x - xmin) / (xmax - xmin) * larg

    def py(y):
        return baixo + (y - ymin) / (ymax - ymin) * alt

    for x in range(math.ceil(xmin), math.floor(xmax) + 1):
        d.add(Line(px(x), baixo, px(x), baixo + alt, strokeColor=colors.HexColor('#E2E8F0'), strokeWidth=0.5))
        if x:
            _texto(d, px(x), py(0) - 11, str(x), 8, CINZA)
    passo = max(1, round((ymax - ymin) / 8))
    for y in range(math.ceil(ymin), math.floor(ymax) + 1, passo):
        d.add(Line(esq, py(y), esq + larg, py(y), strokeColor=colors.HexColor('#E2E8F0'), strokeWidth=0.5))
        if y:
            _texto(d, px(0) - 6, py(y) - 3, str(y), 8, CINZA, 'end')
    _seta(d, esq, py(0), esq + larg + 10, py(0))
    _seta(d, px(0), baixo, px(0), baixo + alt + 10)
    _texto(d, esq + larg + 14, py(0) - 3, rx, 10, ancora='start')
    _texto(d, px(0) + 10, baixo + alt + 6, ry, 10, ancora='start')
    _texto(d, px(0) - 7, py(0) - 11, '0', 8, CINZA)
    return px, py


def _curva(d, px, py, f, xmin, xmax, ymin, ymax, cor=AZUL):
    pontos = []
    for i in range(121):
        x = xmin + (xmax - xmin) * i / 120
        y = f(x)
        if ymin <= y <= ymax:
            pontos += [px(x), py(y)]
    d.add(PolyLine(pontos, strokeColor=cor, strokeWidth=2))


def _recta(tema):
    d = Drawing(LARGURA, ALTURA)
    px, py = _eixos(d, -2, 5, -6, 6)
    _curva(d, px, py, lambda x: 2 * x - 4, -2, 5, -6, 6)
    _ponto(d, px(2), py(0))
    _ponto(d, px(0), py(-4), AZUL)
    _texto(d, px(2) + 6, py(0) + 6, 'zero (2; 0)', 9, VERMELHO, 'start')
    _texto(d, px(0) + 7, py(-4) - 3, '(0; -4)', 9, AZUL, 'start')
    _texto(d, px(4), py(5), 'y = 2x - 4', 11, AZUL, 'end', True)
    return ('Gráfico de uma função do 1.º grau (exemplo ilustrativo)',
            ['A recta representa $y = 2x - 4$.', 'Zero da função: $x = 2$, onde a recta corta o eixo das abcissas.',
             'Ordenada na origem: $y = -4$, onde a recta corta o eixo das ordenadas.',
             'Declive 2 (positivo): a função é crescente.', 'Para $x > 2$ tem-se $y > 0$; para $x < 2$ tem-se $y < 0$.'], d)


def _sistema(tema):
    d = Drawing(LARGURA, ALTURA)
    px, py = _eixos(d, -1, 6, -2, 6)
    _curva(d, px, py, lambda x: x - 1, -1, 6, -2, 6)
    _curva(d, px, py, lambda x: -x + 5, -1, 6, -2, 6, OURO)
    _ponto(d, px(3), py(2))
    _texto(d, px(3), py(2) + 8, 'P (3; 2)', 10, VERMELHO, negrito=True)
    _texto(d, px(5.2), py(5), 'y = x - 1', 10, AZUL, 'end')
    _texto(d, px(0.4), py(5.2), 'y = -x + 5', 10, OURO, 'start')
    return ('Resolução gráfica de um sistema de duas equações (exemplo ilustrativo)',
            ['Cada equação é representada por uma recta.', 'O ponto de intersecção P pertence às duas rectas.',
             'A solução do sistema é o par $(3; 2)$.', 'Verificação: $3 - 1 = 2$ e $-3 + 5 = 2$.'], d)


def _parabola(tema):
    d = Drawing(LARGURA, ALTURA)
    px, py = _eixos(d, -1, 5, -2, 6)
    _curva(d, px, py, lambda x: x * x - 4 * x + 3, -1, 5, -2, 6)
    d.add(Line(px(2), py(-2), px(2), py(5.5), strokeColor=CINZA, strokeDashArray=[3, 3]))
    for x, y in ((1, 0), (3, 0)):
        _ponto(d, px(x), py(y))
    _ponto(d, px(2), py(-1), OURO)
    _texto(d, px(2) + 6, py(-1) - 10, 'vértice V (2; -1)', 9, ancora='start')
    _texto(d, px(2) + 4, py(5.3), 'eixo x = 2', 9, CINZA, 'start')
    _texto(d, px(0.1), py(3) + 8, '(0; 3)', 9, AZUL, 'start')
    return ('Parábola de uma função quadrática (exemplo ilustrativo)',
            ['Representa $y = x^{2} - 4x + 3$.', 'Zeros: $x = 1$ e $x = 3$.', 'Vértice (mínimo): $V(2; -1)$.',
             'Eixo de simetria: $x = 2$.', 'Concavidade voltada para cima porque $a = 1 > 0$.',
             'Sinal: $y < 0$ entre os zeros e $y > 0$ fora deles.'], d)


def _recta_real(tema):
    d = Drawing(LARGURA, ALTURA)
    y, px = 110, lambda x: 170 + x * 36
    _seta(d, 10, y, 332, y)
    for x in range(-4, 5):
        d.add(Line(px(x), y - 4, px(x), y + 4, strokeColor=colors.black))
        _texto(d, px(x), y - 18, str(x), 10)
    d.add(Line(px(-2), y, px(3), y, strokeColor=AZUL, strokeWidth=4))
    _ponto(d, px(-2), y, AZUL, aberto=True)
    _ponto(d, px(3), y, AZUL)
    _texto(d, px(0.5), y + 16, 'conjunto-solução', 11, AZUL, negrito=True)
    _texto(d, px(-2), y + 34, 'extremo excluído', 9, CINZA)
    _texto(d, px(3), y + 34, 'extremo incluído', 9, CINZA)
    return ('Representação de um intervalo na recta real (exemplo ilustrativo)',
            ['Intervalo $-2 < x \\leq 3$.', 'Bola aberta em -2: o número não pertence ao conjunto.',
             'Bola fechada em 3: o número pertence ao conjunto.', 'Na notação de intervalos: $\\left]-2;\\, 3\\right]$.',
             'Os números crescem da esquerda para a direita.'], d)


def _recta_solucao(tema):
    d = Drawing(LARGURA, ALTURA)
    y, px = 100, lambda x: 170 + x * 32
    _seta(d, 8, y, 334, y)
    for x in range(-4, 5):
        d.add(Line(px(x), y - 4, px(x), y + 4, strokeColor=colors.black))
        _texto(d, px(x), y - 20, str(x), 12)
    d.add(Line(12, y, px(-2), y, strokeColor=AZUL, strokeWidth=5))
    d.add(Line(px(1), y, 322, y, strokeColor=AZUL, strokeWidth=5))
    _ponto(d, px(-2), y, AZUL, aberto=True)
    _ponto(d, px(1), y, AZUL)
    _texto(d, px(-2), y + 26, 'aberto', 11, CINZA)
    _texto(d, px(1), y + 26, 'fechado', 11, CINZA)
    _texto(d, 170, 160, 'x < -2  ou  x >= 1', 14, AZUL, negrito=True)
    return ('Conjunto-solução na recta real (exemplo ilustrativo)',
            ['Solução de $\\frac{x-1}{x+2} \\geq 0$.', 'Bola aberta em -2: anula o denominador.',
             'Bola fechada em 1: anula o numerador e a desigualdade admite a igualdade.',
             '$S = \\left]-\\infty;\\, -2\\right[ \\cup \\left[1;\\, +\\infty\\right[$.'], d)


def _triangulo(tema):
    d = Drawing(LARGURA, ALTURA)
    d.add(Polygon([70, 40, 270, 40, 70, 190], fillColor=CLARO, strokeColor=AZUL, strokeWidth=2))
    d.add(Rect(70, 40, 14, 14, fillColor=None, strokeColor=AZUL))
    _texto(d, 170, 24, 'cateto a = 4', 11)
    _texto(d, 62, 112, 'cateto b = 3', 11, ancora='end')
    _texto(d, 184, 122, 'hipotenusa c = 5', 11, VERMELHO, 'start', True)
    _texto(d, 62, 36, 'C', 11, ancora='end', negrito=True)
    _texto(d, 280, 36, 'B', 11, negrito=True)
    _texto(d, 70, 196, 'A', 11, negrito=True)
    return ('Triângulo rectângulo e Teorema de Pitágoras (exemplo ilustrativo)',
            ['O ângulo recto está em C (marcado com o quadrado).', 'A hipotenusa é o lado oposto ao ângulo recto, o maior.',
             'Teorema de Pitágoras: $c^{2} = a^{2} + b^{2}$.', 'Verificação: $5^{2} = 4^{2} + 3^{2} = 25$.',
             'Razões no ângulo B: $\\sin B = \\frac{3}{5}$ e $\\cos B = \\frac{4}{5}$.'], d)


def _circulo_trig(tema):
    d = Drawing(LARGURA, ALTURA)
    cx, cy, r = 170, 105, 82
    d.add(Circle(cx, cy, r, fillColor=None, strokeColor=AZUL, strokeWidth=1.6))
    _seta(d, cx - r - 24, cy, cx + r + 30, cy)
    _seta(d, cx, cy - r - 18, cx, cy + r + 20)
    x, y = cx + r * math.cos(math.radians(30)), cy + r * math.sin(math.radians(30))
    d.add(Line(cx, cy, x, y, strokeColor=VERMELHO, strokeWidth=2))
    d.add(Line(x, y, x, cy, strokeColor=OURO, strokeWidth=2))
    d.add(Line(cx, cy, x, cy, strokeColor=AZUL, strokeWidth=3))
    _ponto(d, x, y)
    _texto(d, x + 6, y + 4, 'P', 11, VERMELHO, 'start', True)
    _texto(d, cx + 28, cy + 4, '30°', 10)
    _texto(d, (cx + x) / 2, cy - 12, 'cos 30°', 10, AZUL)
    _texto(d, x + 6, (cy + y) / 2 - 4, 'sen 30°', 10, OURO, 'start')
    _texto(d, cx + r + 8, cy - 12, '1', 9, CINZA)
    _texto(d, cx + 10, cy + r + 4, '1', 9, CINZA)
    return ('Círculo trigonométrico (exemplo com o ângulo de 30°)',
            ['O raio do círculo mede 1.', 'A abcissa de P é o co-seno do ângulo: $\\cos 30^{\\circ} = \\frac{\\sqrt{3}}{2}$.',
             'A ordenada de P é o seno: $\\sin 30^{\\circ} = \\frac{1}{2}$.',
             'Para qualquer ângulo: $\\sin^{2} a + \\cos^{2} a = 1$.'], d)


def _circunferencia(tema):
    d = Drawing(LARGURA, ALTURA)
    d.add(Circle(170, 105, 85, fillColor=CLARO, strokeColor=AZUL, strokeWidth=2))
    d.add(Line(85, 105, 255, 105, strokeColor=OURO, strokeWidth=2))
    d.add(Line(170, 105, 230, 165, strokeColor=VERMELHO, strokeWidth=2))
    _ponto(d, 170, 105, AZUL)
    _texto(d, 162, 92, 'O (centro)', 10, ancora='end')
    _texto(d, 212, 92, 'diâmetro d', 10, OURO)
    _texto(d, 188, 140, 'raio r', 10, VERMELHO, 'end')
    _texto(d, 170, 8, 'circunferência (linha) e círculo (região)', 10, CINZA)
    return ('Elementos da circunferência e do círculo',
            ['Raio $r$: distância do centro a qualquer ponto da circunferência.', 'Diâmetro: $d = 2r$.',
             'Perímetro: $P = 2 \\pi r$.', 'Área do círculo: $A = \\pi r^{2}$.'], d)


def _rectangulo(tema):
    d = Drawing(LARGURA, ALTURA)
    for i in range(6):
        for j in range(4):
            d.add(Rect(50 + i * 40, 30 + j * 40, 40, 40, fillColor=CLARO, strokeColor=AZUL, strokeWidth=0.8))
    d.add(Rect(50, 30, 240, 160, fillColor=None, strokeColor=AZUL, strokeWidth=2.4))
    _texto(d, 170, 14, 'comprimento c = 6 m', 11)
    _texto(d, 44, 108, 'largura l = 4 m', 11, ancora='end')
    _texto(d, 70, 176, '1 m²', 9, VERMELHO)
    return ('Área e perímetro de um rectângulo (exemplo ilustrativo)',
            ['Cada quadradinho tem 1 metro de lado: área de $1$ metro quadrado.', 'Área: $A = c \\times l = 6 \\times 4 = 24$ metros quadrados.',
             'Perímetro: $P = 2(c + l) = 20$ metros.', 'A área mede a superfície; o perímetro mede o contorno.'], d)


def _barras(tema):
    d = Drawing(LARGURA, ALTURA)
    valores = [('A', 4), ('B', 7), ('C', 10), ('D', 6), ('E', 3)]
    _seta(d, 40, 30, 320, 30)
    _seta(d, 40, 30, 40, 195)
    for v in range(2, 11, 2):
        d.add(Line(40, 30 + v * 15, 310, 30 + v * 15, strokeColor=colors.HexColor('#E2E8F0')))
        _texto(d, 34, 27 + v * 15, str(v), 9, CINZA, 'end')
    for i, (nome, v) in enumerate(valores):
        d.add(Rect(58 + i * 52, 30, 34, v * 15, fillColor=OURO if v == 10 else AZUL, strokeColor=None))
        _texto(d, 75 + i * 52, 34 + v * 15, str(v), 10, negrito=True)
        _texto(d, 75 + i * 52, 16, nome, 11)
    _texto(d, 180, 2, 'categorias (dados hipotéticos)', 9, CINZA)
    _texto(d, 46, 196, 'frequência', 9, CINZA, 'start')
    return ('Gráfico de barras e medidas estatísticas (dados hipotéticos)',
            ['Cada barra mostra a frequência absoluta de uma categoria.', 'Total: $4 + 7 + 10 + 6 + 3 = 30$.',
             'Moda: categoria C (a de maior frequência).', 'Frequência relativa de C: $\\frac{10}{30} = \\frac{1}{3}$.'], d)


def _fraccao(tema):
    d = Drawing(LARGURA, ALTURA)
    for i in range(4):
        d.add(Wedge(100, 110, 75, i * 90, (i + 1) * 90, fillColor=AZUL if i < 3 else colors.white,
                    strokeColor=OURO, strokeWidth=1.5))
    for i in range(4):
        d.add(Rect(205, 40 + i * 35, 70, 35, fillColor=AZUL if i < 3 else colors.white, strokeColor=OURO, strokeWidth=1.5))
    _texto(d, 100, 16, '3 partes em 4', 11)
    _texto(d, 240, 16, '75 por cento', 11)
    return ('Uma fracção como parte de um todo',
            ['O todo está dividido em 4 partes iguais.', 'Estão pintadas 3 partes: $\\frac{3}{4}$.',
             'O numerador (3) conta as partes tomadas; o denominador (4) as partes em que se dividiu o todo.',
             'Em percentagem: $\\frac{3}{4} = \\frac{75}{100}$, isto é, 75%.'], d)


def _movimento(tema):
    d = Drawing(LARGURA, ALTURA)
    px, py = _eixos(d, 0, 6, 0, 14, 't (s)', 's (m)')
    _curva(d, px, py, lambda t: 2 + 2 * t, 0, 6, 0, 14)
    for t in (0, 2, 4):
        _ponto(d, px(t), py(2 + 2 * t))
    d.add(PolyLine([px(2), py(6), px(4), py(6), px(4), py(10)], strokeColor=CINZA, strokeDashArray=[3, 3]))
    _texto(d, px(3), py(6) - 11, 'variação do tempo', 8, CINZA)
    _texto(d, px(4) + 5, py(8), 'variação da posição', 8, CINZA, 'start')
    return ('Gráfico posição-tempo do movimento rectilíneo uniforme (exemplo ilustrativo)',
            ['Posição inicial: 2 metros.', 'Equação do movimento: $s = 2 + 2t$ (unidades SI).',
             'O declive da recta é a velocidade: $v = \\frac{4}{2} = 2$ metros por segundo.',
             'Recta inclinada: velocidade constante e diferente de zero.'], d)


def _forcas(tema):
    d = Drawing(LARGURA, ALTURA)
    d.add(Line(40, 70, 300, 70, strokeColor=CINZA, strokeWidth=2))
    d.add(Rect(135, 70, 70, 50, fillColor=CLARO, strokeColor=AZUL, strokeWidth=2))
    _texto(d, 170, 92, 'corpo', 10)
    _seta(d, 170, 120, 170, 195, VERMELHO, 2)
    _seta(d, 170, 70, 170, 5, AZUL, 2)
    _seta(d, 205, 95, 300, 95, OURO, 2)
    _seta(d, 135, 95, 75, 95, CINZA, 2)
    _texto(d, 180, 185, 'N (reacção normal)', 10, VERMELHO, 'start')
    _texto(d, 180, 10, 'P (peso)', 10, AZUL, 'start')
    _texto(d, 300, 103, 'F (força aplicada)', 10, OURO, 'end')
    _texto(d, 75, 103, 'atrito', 10, CINZA, 'start')
    return ('Forças sobre um corpo num plano horizontal',
            ['O peso $P = mg$ aponta verticalmente para baixo.', 'A reacção normal é perpendicular à superfície.',
             'O atrito opõe-se ao deslizamento.', 'Sem aceleração vertical: $N = P$.',
             'Na horizontal, a resultante é a força aplicada menos o atrito (2.ª lei de Newton).'], d)


def _circuito(tema):
    d = Drawing(LARGURA, ALTURA)
    for x1, y1, x2, y2 in ((60, 40, 280, 40), (60, 170, 135, 170), (205, 170, 280, 170), (60, 40, 60, 90),
                           (60, 120, 60, 170), (280, 40, 280, 170)):
        d.add(Line(x1, y1, x2, y2, strokeColor=colors.black, strokeWidth=1.6))
    d.add(Line(45, 120, 75, 120, strokeColor=AZUL, strokeWidth=2))
    d.add(Line(52, 90, 68, 90, strokeColor=AZUL, strokeWidth=5))
    d.add(Rect(135, 158, 70, 24, fillColor=CLARO, strokeColor=AZUL, strokeWidth=2))
    _texto(d, 170, 188, 'resistência R', 11)
    _texto(d, 84, 102, 'pilha U', 11, ancora='start')
    _texto(d, 36, 116, '+', 13)
    _texto(d, 36, 82, '-', 13)
    _seta(d, 140, 26, 200, 26, VERMELHO, 1.4)
    _texto(d, 170, 12, 'corrente I', 10, VERMELHO)
    return ('Circuito eléctrico simples',
            ['A pilha mantém a diferença de potencial U.', 'A corrente convencional sai do pólo positivo e volta ao negativo.',
             'Lei de Ohm: $U = R I$.', 'Exemplo: com $U = 6$ volts e $R = 3$ ohms, $I = 2$ amperes.'], d)


def _ciclo(titulo, etapas, detalhes):
    d = Drawing(LARGURA, ALTURA)
    pos = [(170, 180), (275, 105), (170, 30), (65, 105)]
    for (x, y), etapa in zip(pos, etapas):
        d.add(Rect(x - 55, y - 14, 110, 28, rx=8, ry=8, fillColor=CLARO, strokeColor=AZUL, strokeWidth=1.5))
        _texto(d, x, y - 4, etapa, 11, negrito=True)
    for x1, y1, x2, y2 in ((225, 172, 265, 122), (265, 88, 225, 38), (115, 38, 75, 88), (75, 122, 115, 172)):
        _seta(d, x1, y1, x2, y2, OURO, 2)
    return titulo, detalhes, d


def _agua(tema):
    return _ciclo('Ciclo da água', ['Evaporação', 'Condensação', 'Precipitação', 'Escoamento'],
                  ['Evaporação: o Sol aquece a água, que passa a vapor.', 'Condensação: o vapor arrefece e forma nuvens.',
                   'Precipitação: a água volta à superfície (chuva, granizo).',
                   'Escoamento e infiltração: a água regressa a rios, lençóis subterrâneos e mares.'])


def _fotossintese(tema):
    d = Drawing(LARGURA, ALTURA)
    d.add(Rect(120, 65, 100, 80, rx=14, ry=14, fillColor=colors.HexColor('#DCFCE7'), strokeColor=colors.HexColor('#15803D'), strokeWidth=2))
    _texto(d, 170, 108, 'cloroplasto', 12, negrito=True)
    _texto(d, 170, 92, '(clorofila)', 10)
    for y, rotulo in ((170, 'luz solar'), (105, 'dióxido de carbono'), (40, 'água')):
        _texto(d, 6, y - 4, rotulo, 10, ancora='start')
        _seta(d, 96, y, 120, 105 + (y - 105) * 0.3, AZUL, 1.6)
    for y, rotulo in ((140, 'glicose'), (70, 'oxigénio')):
        _seta(d, 220, 105 + (y - 105) * 0.3, 262, y, OURO, 1.6)
        _texto(d, 266, y - 4, rotulo, 11, ancora='start')
    return ('Esquema da fotossíntese',
            ['Realiza-se nos cloroplastos, onde a clorofila capta a luz.', 'Entram dióxido de carbono (pelas folhas) e água (pelas raízes).',
             'Saem glicose (alimento da planta) e oxigénio.', 'A energia luminosa fica guardada como energia química.'], d)


def _atomo(tema):
    d = Drawing(LARGURA, ALTURA)
    cx, cy = 170, 105
    for r, n in ((45, 2), (85, 4)):
        d.add(Circle(cx, cy, r, fillColor=None, strokeColor=CINZA, strokeDashArray=[3, 3]))
        for i in range(n):
            a = 2 * math.pi * i / n + math.pi / 4
            _ponto(d, cx + r * math.cos(a), cy + r * math.sin(a), AZUL)
    d.add(Circle(cx, cy, 20, fillColor=OURO, strokeColor=VERMELHO, strokeWidth=1.5))
    _texto(d, cx, cy + 2, '6 p', 10, negrito=True)
    _texto(d, cx, cy - 10, '6 n', 10, negrito=True)
    _texto(d, 268, 196, 'electrões', 10, AZUL, 'start')
    return ('Modelo de Rutherford-Bohr do átomo de carbono',
            ['Núcleo: 6 protões (carga positiva) e 6 neutrões (sem carga).', 'Electrosfera: 6 electrões (carga negativa).',
             'Distribuição por camadas: 2 na primeira e 4 na segunda.', 'Número atómico 6; número de massa 12.',
             'É um modelo: não está desenhado à escala.'], d)


def _linhas(texto, largura, tamanho=9, maximo=4):
    """Parte um texto em linhas que cabem na caixa."""
    texto = re.sub(r'\$+', '', str(texto)).replace('\\', ' ')
    texto = texto.encode('cp1252', 'replace').decode('cp1252')
    linhas, actual = [], ''
    for palavra in texto.split():
        junta = f'{actual} {palavra}'.strip()
        if actual and stringWidth(junta, FONTE, tamanho) > largura:
            linhas.append(actual)
            actual = palavra
        else:
            actual = junta
    linhas.append(actual)
    if len(linhas) > maximo:
        linhas = linhas[:maximo]
        linhas[-1] = linhas[-1][:-1] + '…'
    return linhas


def _mapa(tema, ramos=()):
    """Mapa de conceitos com o que o professor escreveu: o tema ao centro e os objectivos específicos."""
    d = Drawing(LARGURA, ALTURA)
    ramos = [r for r in ramos if str(r).strip()][:3] or ['Conceito', 'Exemplos do quotidiano', 'Aplicação']
    centro = _linhas(tema, 190, 11, 2)
    d.add(Rect(70, 155, 200, 44, rx=10, ry=10, fillColor=AZUL, strokeColor=None))
    for i, linha in enumerate(centro):
        _texto(d, 170, 174 + (len(centro) - 1) * 6 - i * 13, linha, 11, colors.white, negrito=True)
    largura = 105
    for i, ramo in enumerate(ramos):
        x = 170 + (i - (len(ramos) - 1) / 2) * 113
        _seta(d, 170, 155, x, 108, OURO, 1.6)
        d.add(Rect(x - largura / 2, 30, largura, 76, rx=8, ry=8, fillColor=CLARO, strokeColor=AZUL, strokeWidth=1.2))
        linhas = _linhas(ramo, largura - 10, 9, 5)
        for j, linha in enumerate(linhas):
            _texto(d, x, 68 + (len(linhas) - 1) * 5.5 - j * 11 - 3, linha, 9)
    _texto(d, 170, 10, 'Mapa de conceitos da aula', 9, CINZA)
    return ('Mapa de conceitos da aula',
            ['Ao centro está o tema.', 'Cada caixa é um dos objectivos específicos da aula.',
             'No fim da aula, cada aluno deve conseguir explicar as ligações do centro a cada caixa.'], d)


def _fluxograma(titulo, etapas, detalhes):
    d = Drawing(LARGURA, ALTURA)
    passo = ALTURA / len(etapas)
    for i, etapa in enumerate(etapas):
        y = ALTURA - (i + 1) * passo + 8
        d.add(Rect(45, y, 250, passo - 12, rx=7, ry=7, fillColor=CLARO, strokeColor=AZUL, strokeWidth=1.3))
        _texto(d, 170, y + (passo - 12) / 2 - 4, f'{i + 1}. {etapa}', 12, negrito=True)
        if i < len(etapas) - 1:
            _seta(d, 170, y, 170, y - 12, OURO, 2)
    return titulo, detalhes, d


def _passos(tema, ramos=()):
    return _fluxograma('Passos para resolver um problema',
                       ['Compreender: dados e pedido', 'Planificar: que lei ou fórmula usar', 'Executar: calcular passo a passo',
                        'Verificar: unidades e sentido do resultado'],
                       ['Ler o enunciado e separar os dados do que se pede.', 'Escolher a estratégia antes de calcular.',
                        'Escrever cada passo numa linha.', 'Substituir o resultado para confirmar que serve.'])


def _percurso_estudo(tema, ramos=()):
    return _fluxograma('Percurso de estudo do tema', ['Observar o caso ou o texto', 'Explicar com os conceitos da aula',
                                                      'Aplicar a uma situação do quotidiano', 'Avaliar e concluir'],
                       ['Partir de uma situação conhecida do aluno.', 'Usar o vocabulário da disciplina.',
                        'Ligar o conceito à vida da comunidade.', 'Cada aluno formula a sua conclusão.'])


def _fluxo_inequacao(tema):
    return _fluxograma('Algoritmo de resolução de inequações fraccionárias',
                       ['Passar tudo para o 1.º membro', 'Reduzir ao mesmo denominador', 'Zeros do numerador e do denominador',
                        'Quadro de variação de sinais', 'Escrever o conjunto-solução'],
                       ['Nunca se multiplica em cruz por uma expressão com a incógnita.',
                        'Condição de existência: o denominador é diferente de zero.',
                        'Zeros do denominador ficam sempre excluídos.', 'O sinal da desigualdade decide os intervalos a escolher.'])


def _hiperbole(tema):
    d = Drawing(LARGURA, ALTURA)
    for x0, x1 in ((-7, -2), (1, 7)):
        esq, larg = 24 + (x0 + 7) / 14 * (LARGURA - 48), (x1 - x0) / 14 * (LARGURA - 48)
        d.add(Rect(esq, 16, larg, ALTURA - 34, fillColor=colors.HexColor('#DCFCE7'), strokeColor=None))
    px, py = _eixos(d, -7, 7, -5, 6)
    d.add(Line(px(-2), py(-5), px(-2), py(6), strokeColor=VERMELHO, strokeDashArray=[4, 3]))
    d.add(Line(px(-7), py(1), px(7), py(1), strokeColor=CINZA, strokeDashArray=[2, 3]))
    for x0, x1 in ((-7, -2.01), (-1.99, 7)):
        _curva(d, px, py, lambda x: (x - 1) / (x + 2), x0, x1, -5, 6)
    _ponto(d, px(-2), py(0), aberto=True)
    _ponto(d, px(1), py(0), AZUL)
    _texto(d, px(-2) - 5, py(-3), 'x = -2 (excluído)', 9, VERMELHO, 'end')
    _texto(d, px(1) + 5, py(0) - 22, 'zero: x = 1', 9, AZUL, 'start')
    return ('Interpretação geométrica de uma inequação fraccionária (exemplo ilustrativo)',
            ['Inequação $\\frac{x-1}{x+2} \\geq 0$.', 'Há uma assíntota vertical em $x = -2$, onde o denominador se anula.',
             'O gráfico corta o eixo das abcissas em $x = 1$.',
             'Nas zonas sombreadas a fracção é positiva ou nula: $x < -2$ ou $x \\geq 1$.'], d)


def _quadro_sinais(tema):
    d = Drawing(LARGURA, ALTURA)
    colunas = ['x < -2', '-2', '-2 < x < 1', '1', 'x > 1']
    linhas = [('x - 1', ['-', '-', '-', '0', '+']), ('x + 2', ['-', '0', '+', '+', '+']),
              ('quociente', ['+', 'n.d.', '-', '0', '+'])]
    xs = [95, 150, 205, 262, 308]
    _texto(d, 40, 178, 'x', 12, AZUL, negrito=True)
    for x, rotulo in zip(xs, colunas):
        _texto(d, x, 178, rotulo, 10, AZUL, negrito=True)
    for i, (nome, sinais) in enumerate(linhas):
        y = 148 - i * 30
        d.add(Line(5, y + 20, 335, y + 20, strokeColor=CINZA, strokeWidth=0.6))
        _texto(d, 40, y, nome, 11)
        for x, s in zip(xs, sinais):
            _texto(d, x, y, s, 13, VERMELHO if s in ('n.d.', '0') else colors.black)
    d.add(Line(72, 62, 72, 195, strokeColor=CINZA, strokeWidth=0.8))
    _seta(d, 20, 28, 325, 28)
    d.add(Line(20, 28, 110, 28, strokeColor=AZUL, strokeWidth=4))
    d.add(Line(230, 28, 310, 28, strokeColor=AZUL, strokeWidth=4))
    _ponto(d, 110, 28, AZUL, aberto=True)
    _ponto(d, 230, 28, AZUL)
    _texto(d, 110, 10, '-2', 10)
    _texto(d, 230, 10, '1', 10)
    return ('Quadro de variação de sinais e solução na recta real (exemplo ilustrativo)',
            ['Cada factor tem a sua linha; o sinal do quociente sai da regra dos sinais.',
             'n.d.: não definido, porque o denominador é zero.', 'Para $\\frac{x-1}{x+2} \\geq 0$ escolhem-se os sinais positivos e o zero.',
             'Solução: $\\left]-\\infty;\\, -2\\right[ \\cup \\left[1;\\, +\\infty\\right[$.'], d)


def _resistencia(d, x, y, largura, rotulo):
    pontos = [x, y]
    for i in range(6):
        pontos += [x + largura * (i + 0.5) / 6, y + (9 if i % 2 == 0 else -9)]
    pontos += [x + largura, y]
    d.add(PolyLine(pontos, strokeColor=AZUL, strokeWidth=1.8))
    _texto(d, x + largura / 2, y + 16, rotulo, 12, negrito=True)


def _fio(d, *pontos):
    d.add(PolyLine(list(pontos), strokeColor=colors.black, strokeWidth=1.4))


def _terminais(d, y, a=20, b=320):
    for x, nome in ((a, 'A'), (b, 'B')):
        _ponto(d, x, y, colors.black)
        _texto(d, x, y - 18, nome, 12, negrito=True)


def _resistores_serie(tema):
    d = Drawing(LARGURA, ALTURA)
    _fio(d, 20, 105, 70, 105)
    _resistencia(d, 70, 105, 80, 'R1')
    _fio(d, 150, 105, 190, 105)
    _resistencia(d, 190, 105, 80, 'R2')
    _fio(d, 270, 105, 320, 105)
    _seta(d, 28, 118, 60, 118, VERMELHO, 1.6)
    _texto(d, 44, 124, 'I', 11, VERMELHO)
    _terminais(d, 105)
    _texto(d, 170, 50, 'a mesma corrente percorre R1 e R2', 11, CINZA)
    return ('Resistores em série entre A e B',
            ['Há um único percurso: a corrente é a mesma em todos.', 'As tensões somam-se: $U = U_{1} + U_{2}$.',
             '$R_{eq} = R_{1} + R_{2}$.', '$R_{eq}$ é maior do que a maior das resistências.'], d)


def _resistores_paralelo(tema):
    d = Drawing(LARGURA, ALTURA)
    _fio(d, 20, 105, 80, 105)
    _fio(d, 260, 105, 320, 105)
    for y, nome in ((160, 'R1'), (50, 'R2')):
        _fio(d, 80, 105, 80, y, 125, y)
        _resistencia(d, 125, y, 90, nome)
        _fio(d, 215, y, 260, y, 260, 105)
        _seta(d, 88, y + 10, 115, y + 10, VERMELHO, 1.4)
    _ponto(d, 80, 105, colors.black)
    _ponto(d, 260, 105, colors.black)
    _terminais(d, 105)
    _texto(d, 170, 105, 'mesma tensão U nos dois ramos', 10, CINZA)
    return ('Resistores em paralelo entre os nós A e B',
            ['Os dois ramos ligam os mesmos nós: a tensão é a mesma.', 'As correntes somam-se: $I = I_{1} + I_{2}$.',
             '$\\frac{1}{R_{eq}} = \\frac{1}{R_{1}} + \\frac{1}{R_{2}}$.', '$R_{eq}$ é menor do que a menor das resistências.'], d)


def _resistores_misto(tema):
    d = Drawing(LARGURA, ALTURA)
    _fio(d, 20, 105, 45, 105)
    _resistencia(d, 45, 105, 70, 'R1')
    _fio(d, 115, 105, 150, 105)
    for y, nome in ((160, 'R2'), (50, 'R3')):
        _fio(d, 150, 105, 150, y, 180, y)
        _resistencia(d, 180, y, 75, nome)
        _fio(d, 255, y, 285, y, 285, 105)
    _fio(d, 285, 105, 320, 105)
    _ponto(d, 150, 105, colors.black)
    _ponto(d, 285, 105, colors.black)
    _terminais(d, 105)
    return ('Associação mista: R1 em série com o paralelo de R2 e R3',
            ['Primeiro reduz-se o grupo em paralelo (R2 e R3).', 'Depois soma-se em série com R1.',
             '$R_{eq} = R_{1} + \\frac{R_{2} \\cdot R_{3}}{R_{2} + R_{3}}$.',
             'Para correntes e tensões parciais, regressa-se ao circuito original.'], d)


def _placas(d, x, y, rotulo):
    for dx in (-5, 5):
        d.add(Line(x + dx, y - 16, x + dx, y + 16, strokeColor=AZUL, strokeWidth=2.4))
    _texto(d, x, y + 21, rotulo, 12, negrito=True)


def _capacitores(tema):
    d = Drawing(LARGURA, ALTURA)
    _texto(d, 20, 196, 'Série: a mesma carga Q', 11, AZUL, 'start', True)
    _fio(d, 40, 160, 115, 160)
    _placas(d, 120, 160, 'C1')
    _fio(d, 125, 160, 215, 160)
    _placas(d, 220, 160, 'C2')
    _fio(d, 225, 160, 300, 160)
    _terminais(d, 160, 40, 300)
    _texto(d, 20, 108, 'Paralelo: a mesma tensão U', 11, AZUL, 'start', True)
    _fio(d, 40, 55, 100, 55)
    _fio(d, 240, 55, 300, 55)
    for y, nome in ((84, 'C1'), (26, 'C2')):
        _fio(d, 100, 55, 100, y, 165, y)
        _placas(d, 170, y, nome)
        _fio(d, 175, y, 240, y, 240, 55)
    _terminais(d, 55, 40, 300)
    return ('Capacitores em série (em cima) e em paralelo (em baixo)',
            ['Em série a carga é a mesma: $\\frac{1}{C_{eq}} = \\frac{1}{C_{1}} + \\frac{1}{C_{2}}$.',
             'Em paralelo a tensão é a mesma: $C_{eq} = C_{1} + C_{2}$.', 'Capacidade: $C = \\frac{Q}{U}$.',
             'As regras são as inversas das dos resistores.'], d)


# ---------------------------------------------------------------- figuras calculadas com os valores do próprio plano
# Figuras de equações com valores fixos: num plano gerado dão lugar às do Exemplo 1 (ou a nenhuma)
DE_EQUACAO = {'recta', 'recta_solucao', 'sistema', 'parabola', 'recta_real', 'hiperbole', 'quadro_sinais'}
RELACOES = {'maior': ('>', '>'), 'maior_igual': ('>=', '\\geq'), 'menor': ('<', '<'), 'menor_igual': ('<=', '\\leq'),
            'igual': ('=', '='), '': ('', '')}


def _polinomio(coeficientes):
    """Coeficientes do maior grau para o menor (grau até 2), ou None."""
    if not isinstance(coeficientes, list) or not 0 < len(coeficientes) <= 3:
        return None
    if not all(isinstance(c, (int, float)) and not isinstance(c, bool) and abs(c) <= 1000 for c in coeficientes):
        return None
    while coeficientes and not coeficientes[0]:
        coeficientes = coeficientes[1:]
    return list(coeficientes) or None


def _valor(p, x):
    total = 0
    for c in p:
        total = total * x + c
    return total


def _raizes(p):
    if len(p) == 2:
        return [-p[1] / p[0]]
    if len(p) == 3:
        a, b, c = p
        delta = b * b - 4 * a * c
        if delta < 0:
            return []
        return sorted({(-b - math.sqrt(delta)) / (2 * a), (-b + math.sqrt(delta)) / (2 * a)})
    return []


def _n(v):
    return f'{round(v, 2) + 0:g}'.replace('.', ',')


def _expressao(p, potencia):
    """'x^{2} - 4' (LaTeX) ou 'x² - 4' (desenho)."""
    texto = ''
    for i, c in enumerate(p):
        grau = len(p) - 1 - i
        if not c:
            continue
        numero = '' if abs(c) == 1 and grau else _n(abs(c))
        termo = numero + ('' if not grau else 'x' if grau == 1 else potencia)
        texto += (f' {"-" if c < 0 else "+"} ' if texto else '-' if c < 0 else '') + termo
    return texto or '0'


def ler_grafico(dados):
    """(numerador, denominador, relação) a partir do que veio com o Exemplo 1; None se não servir para desenhar."""
    if not isinstance(dados, dict):
        return None
    num = _polinomio(dados.get('numerador'))
    den = _polinomio(dados.get('denominador') or [1])
    relacao = str(dados.get('relacao') or '')
    if not num or not den or relacao not in RELACOES or (len(num) == 1 and len(den) == 1):
        return None
    if any(abs(r) > 12 for r in _raizes(num) + _raizes(den)):      # fora disto o desenho fica ilegível
        return None
    return num, den, relacao


def do_plano(disciplina, tema, unidade, grafico):
    """Figuras de um plano gerado: as equações saem com os valores do plano; nunca um exemplo alheio."""
    chaves = [c for c in escolher(disciplina, tema, unidade) if c not in DE_EQUACAO]
    lido = ler_grafico(grafico)
    if lido:
        base = dict(zip(('numerador', 'denominador', 'relacao'), lido))
        tipos = ['grafico'] + (['quadro', 'solucao'] if base['relacao'] else [])
        chaves = [{'tipo': tipos[0], **base}] + chaves[:1] + [{'tipo': t, **base} for t in tipos[1:]]
    return chaves


def _analise(num, den, relacao):
    """Pontos críticos, sinais por troço, conjunto-solução em troços (início, fim, fecha_início, fecha_fim)."""
    zeros_den = _raizes(den) if len(den) > 1 else []
    criticos = []
    for r in sorted(_raizes(num) + zeros_den):
        if not criticos or r - criticos[-1] > 1e-9:
            criticos.append(r)
    nulo = lambda p, x: abs(_valor(p, x)) < 1e-7
    cortes = [-math.inf] + criticos + [math.inf]
    pecas = []                                             # alternam intervalo, ponto, intervalo…
    for i in range(len(cortes) - 1):
        a, b = cortes[i], cortes[i + 1]
        meio = 0 if math.isinf(a) and math.isinf(b) else b - 1 if math.isinf(a) else a + 1 if math.isinf(b) else (a + b) / 2
        pecas.append(('intervalo', a, b, meio))
        if not math.isinf(b):
            pecas.append(('ponto', b, b, b))

    def serve(tipo, x):
        if len(den) > 1 and nulo(den, x):
            return False
        v = 0 if nulo(num, x) else _valor(num, x) / _valor(den, x)
        return {'>': v > 0, '>=': v >= 0, '<': v < 0, '<=': v <= 0, '=': v == 0}.get(RELACOES[relacao][0], False)

    solucao, aberta = [], None
    for tipo, a, b, x in pecas + [('fim', 0, 0, 0)]:
        if tipo != 'fim' and serve(tipo, x):
            if aberta is None:
                aberta = [a, b, tipo == 'ponto', tipo == 'ponto']
            else:
                aberta[1], aberta[3] = b, tipo == 'ponto'
        elif aberta:
            solucao.append(tuple(aberta))
            aberta = None
    return criticos, pecas, solucao


def _conjunto(solucao):
    if not solucao:
        return '\\emptyset'
    partes = []
    for a, b, fa, fb in solucao:
        if a == b:
            partes.append('\\{' + _n(a) + '\\}')
            continue
        esq = '\\left[' if fa else '\\left]'
        dir_ = '\\right]' if fb else '\\right['
        partes.append(f'{esq}{"-\\infty" if math.isinf(a) else _n(a)};\\, {"+\\infty" if math.isinf(b) else _n(b)}{dir_}')
    return ' \\cup '.join(partes)


def _calculada(dados):
    num, den, relacao, tipo = dados['numerador'], dados['denominador'], dados['relacao'], dados['tipo']
    criticos, pecas, solucao = _analise(num, den, relacao)
    fraccao = len(den) > 1
    latex = (f'\\frac{{{_expressao(num, "x^{2}")}}}{{{_expressao(den, "x^{2}")}}}' if fraccao
             else _expressao([c / den[0] for c in num], 'x^{2}'))
    condicao = f'${latex} {RELACOES[relacao][1]} 0$' if relacao else f'$y = {latex}$'
    d = Drawing(LARGURA, ALTURA)
    if tipo == 'grafico':
        xmin, xmax = math.floor(min(criticos + [0])) - 3, math.ceil(max(criticos + [0])) + 3
        f = lambda x: _valor(num, x) / _valor(den, x)
        polos = _raizes(den) if fraccao else []
        ymin, ymax = -6, 6
        if not fraccao:
            valores = [f(xmin + (xmax - xmin) * i / 40) for i in range(41)]
            ymin, ymax = max(-20, math.floor(min(valores + [0]))), min(20, math.ceil(max(valores + [0])))
            ymin, ymax = min(ymin, -2), max(ymax, 2)
        px, py = _eixos(d, xmin, xmax, ymin, ymax)
        limites = [xmin] + polos + [xmax]
        for a, b in zip(limites, limites[1:]):
            _curva(d, px, py, f, a + (0.02 if a in polos else 0), b - (0.02 if b in polos else 0), ymin, ymax)
        for p in polos:
            d.add(Line(px(p), py(ymin), px(p), py(ymax), strokeColor=VERMELHO, strokeDashArray=[4, 3]))
        for z in _raizes(num):
            if not any(abs(z - p) < 1e-9 for p in polos):
                _ponto(d, px(z), py(0), AZUL)
                _texto(d, px(z), py(0) + 6, _n(z), 9, AZUL)
        detalhes = [f'Do Exemplo 1: {condicao}.',
                    'Zeros do numerador: ' + (', '.join(f'$x = {_n(z)}$' for z in _raizes(num)) or 'não há') + '.']
        if polos:
            detalhes.append('O denominador anula-se em ' + ', '.join(f'$x = {_n(p)}$' for p in polos)
                            + ': assíntota vertical ou ponto excluído.')
        return ('Gráfico da expressão do Exemplo 1', detalhes, d)
    if tipo == 'quadro':
        largura = (LARGURA - 70) / len(pecas)
        xs = [70 + largura * (i + 0.5) for i in range(len(pecas))]
        topo, tam = 180, 8 if len(pecas) > 5 else 10
        _texto(d, 35, topo, 'x', 12, AZUL, negrito=True)
        for x, (tipo_peca, a, b, _) in zip(xs, pecas):
            rotulo = (_n(a) if tipo_peca == 'ponto' else f'x < {_n(b)}' if math.isinf(a)
                      else f'x > {_n(a)}' if math.isinf(b) else f'{_n(a)} < x < {_n(b)}')
            _texto(d, x, topo, rotulo, tam, AZUL, negrito=True)
        linhas = [(_expressao(num, 'x²'), lambda x: _valor(num, x), False)]
        if fraccao:
            linhas += [(_expressao(den, 'x²'), lambda x: _valor(den, x), False),
                       ('quociente', lambda x: _valor(num, x) / _valor(den, x) if abs(_valor(den, x)) > 1e-7 else None, True)]
        for i, (nome, funcao, _) in enumerate(linhas):
            y = topo - 34 - i * 34
            d.add(Line(4, y + 22, LARGURA - 4, y + 22, strokeColor=CINZA, strokeWidth=0.6))
            _texto(d, 35, y, nome, 10)
            for x, (_, _, _, amostra) in zip(xs, pecas):
                v = funcao(amostra)
                s = 'n.d.' if v is None else '0' if abs(v) < 1e-7 else '+' if v > 0 else '-'
                _texto(d, x, y, s, 12, VERMELHO if s in ('n.d.', '0') else colors.black)
        d.add(Line(68, topo - 34 * len(linhas) - 8, 68, topo + 14, strokeColor=CINZA, strokeWidth=0.8))
        return ('Quadro de sinais do Exemplo 1', [f'Resolução de {condicao}.', f'Solução: $S = {_conjunto(solucao)}$.'], d)
    # recta real com o conjunto-solução
    menor, maior = math.floor(min(criticos + [0])) - 2, math.ceil(max(criticos + [0])) + 2
    y, px = 100, lambda x: 20 + (x - menor) / (maior - menor) * 300
    _seta(d, 8, y, 334, y)
    for x in criticos:
        d.add(Line(px(x), y - 4, px(x), y + 4, strokeColor=colors.black))
        _texto(d, px(x), y - 20, _n(x), 12)
    for a, b, fa, fb in solucao:
        d.add(Line(12 if math.isinf(a) else px(a), y, 322 if math.isinf(b) else px(b), y, strokeColor=AZUL, strokeWidth=5))
    for x in criticos:
        dentro = any(a <= x <= b and not (x == a and not fa) and not (x == b and not fb) for a, b, fa, fb in solucao)
        _ponto(d, px(x), y, AZUL, aberto=not dentro)
    return ('Conjunto-solução do Exemplo 1 na recta real',
            [f'Solução de {condicao}.', f'$S = {_conjunto(solucao)}$.', 'Bola cheia: o número pertence; bola aberta: não pertence.'], d)


DESENHOS = {
    'recta': _recta, 'recta_solucao': _recta_solucao, 'sistema': _sistema, 'parabola': _parabola, 'recta_real': _recta_real, 'triangulo': _triangulo,
    'trigonometria': _circulo_trig, 'circunferencia': _circunferencia, 'rectangulo': _rectangulo, 'barras': _barras,
    'fraccao': _fraccao, 'movimento': _movimento, 'forcas': _forcas, 'circuito': _circuito, 'agua': _agua,
    'fotossintese': _fotossintese, 'atomo': _atomo, 'hiperbole': _hiperbole, 'quadro_sinais': _quadro_sinais,
    'fluxo_inequacao': _fluxo_inequacao, 'resistores_serie': _resistores_serie,
    'resistores_paralelo': _resistores_paralelo, 'resistores_misto': _resistores_misto, 'capacitores': _capacitores,
}
COM_RAMOS = {'mapa': _mapa, 'passos': _passos, 'percurso_estudo': _percurso_estudo}      # servem qualquer tema

# (disciplinas em que a regra vale, padrão no tema, figuras) — a primeira que acerta ganha
_REGRAS = [
    (r'fisic|electr', r'capacit.*resist|resist.*capacit', ['resistores_serie', 'resistores_paralelo', 'resistores_misto', 'capacitores']),
    (r'fisic|electr', r'capacit|condensador', ['capacitores', 'circuito', 'passos']),
    (r'fisic|electr', r'resist|associac', ['resistores_serie', 'resistores_paralelo', 'resistores_misto']),
    (r'fisic|electr', r'circuito|corrente|\bohm\b|electric', ['circuito', 'resistores_serie', 'resistores_paralelo']),
    (r'fisic', r'\bforcas?\b|newton|atrito', ['forcas', 'passos']),
    (r'fisic', r'movimento|velocidade|cinematic', ['movimento', 'passos']),
    (r'matem|geometr', r'trigonom|\bsenos?\b|co-?seno|tangente', ['trigonometria', 'triangulo', 'passos']),
    (r'matem|geometr', r'pitagoras|triangul', ['triangulo', 'passos']),
    (r'matem', r'sistema', ['sistema', 'passos']),
    (r'matem', r'inequa.*(fraccion|racion)|(fraccion|racion).*inequa', ['hiperbole', 'fluxo_inequacao', 'quadro_sinais', 'recta_solucao']),
    (r'matem', r'equac.*(fraccion|racion)', ['hiperbole', 'passos']),
    (r'matem', r'quadrat|parabol|(2|segundo)\W*(o\W*)?grau', ['parabola', 'passos']),
    (r'matem', r'inequa|intervalo|recta real|numeros (reais|inteiros|racionais|naturais)', ['recta_real', 'passos']),
    (r'matem', r'equac|funcao (linear|afim)|(1|primeiro)\W*(o\W*)?grau|proporcional', ['recta', 'passos']),
    (r'matem|geometr', r'circunferenc|circulo', ['circunferencia', 'passos']),
    (r'matem|geometr', r'\bareas?\b|perimetro|rectang|quadrilater|quadrado', ['rectangulo', 'passos']),
    (r'matem|estatist', r'estatist|frequencia|\bmoda\b|mediana|\bmedia\b|grafico de barras', ['barras', 'passos']),
    (r'matem', r'fraccao|fraccoes|percentag', ['fraccao', 'passos']),
    (r'geograf|ciencias|quimic|biolog', r'ciclo da agua|ciclo hidrologico', ['agua', 'mapa']),
    (r'biolog|ciencias', r'fotossint', ['fotossintese', 'mapa']),
    (r'quimic|fisic|ciencias', r'\batomo|estrutura atomica', ['atomo', 'mapa']),
]


def _sem_acentos(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(texto).lower()) if not unicodedata.combining(c))


def escolher(disciplina, tema, unidade=''):
    """Figuras para o tema (primeiro o tema, depois a unidade). Há sempre pelo menos duas, em qualquer disciplina."""
    disciplina = _sem_acentos(disciplina)
    for texto in (_sem_acentos(tema), _sem_acentos(unidade)):
        for disciplinas, padrao, chaves in _REGRAS:
            if re.search(disciplinas, disciplina) and re.search(padrao, texto):
                return list(chaves)
    calculo = re.search(r'matem|fisic|quimic|estatist|contabil|econom', disciplina)
    return ['mapa', 'passos' if calculo else 'percurso_estudo']


def figura(chave, tema, ramos=(), largura=None):
    """(título, pormenores, desenho); `largura` em pontos reduz o desenho para a coluna."""
    if isinstance(chave, dict):
        titulo, detalhes, desenho = _calculada(chave)
    else:
        titulo, detalhes, desenho = DESENHOS[chave](tema) if chave in DESENHOS else COM_RAMOS.get(chave, _mapa)(tema, ramos)
    if largura:
        k = largura / desenho.width
        desenho.scale(k, k)
        desenho.width, desenho.height = desenho.width * k, desenho.height * k
    return titulo, detalhes, desenho


def png(desenho):
    """A mesma figura em imagem de alta resolução, para o Word."""
    with pymupdf.open(stream=renderPDF.drawToString(desenho), filetype='pdf') as doc:
        return doc[0].get_pixmap(dpi=220).tobytes('png')
