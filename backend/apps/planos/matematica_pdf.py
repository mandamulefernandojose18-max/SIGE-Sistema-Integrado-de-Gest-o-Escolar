"""Matemática vertical e vectorial no PDF (ReportLab), sem navegador nem LibreOffice.

`Fluxo` é um parágrafo que mistura texto e equações $…$: quebra por palavras e parte-se entre linhas/páginas.
Cobre o mesmo LaTeX que o Word recebe (ver escudo/services/latex_omml.py): fracções, raízes, expoentes e índices,
somatórios/integrais/limites, delimitadores, sistemas, matrizes, letras gregas e símbolos.
"""
import os
import re

from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable

from apps.escudo.services import latex_omml as L

ROMANO, NEGRITO, ITALICO = 'Times-Roman', 'Times-Bold', 'Times-Italic'
_CANDIDATAS = [
    '/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 'C:/Windows/Fonts/times.ttf', 'C:/Windows/Fonts/cambria.ttc',
    'C:/Windows/Fonts/seguisym.ttf',
]
_reservas = None


def _fontes_reserva():
    global _reservas
    if _reservas is None:
        _reservas = []
        for i, caminho in enumerate(_CANDIDATAS):
            if os.path.exists(caminho):
                try:
                    pdfmetrics.registerFont(TTFont(f'SigeMat{i}', caminho))
                    _reservas.append(f'SigeMat{i}')
                except Exception:  # noqa: BLE001 - fonte ilegível: passa à seguinte
                    pass
    return _reservas


def _fonte_de(c, base):
    try:
        c.encode('cp1252')
        return base
    except UnicodeEncodeError:
        for nome in _fontes_reserva():
            if ord(c) in pdfmetrics.getFont(nome).face.charToGlyph:
                return nome
        return base


def _cor(c):
    return getattr(c, '_cor_sige', colors.black)


class Caixa:
    w = a = d = 0.0

    def desenhar(self, c, x, y):
        pass


class Texto(Caixa):
    def __init__(self, s, tam, fonte=ROMANO, cor=None):
        self.tam, self.cor, self.partes = tam, cor, []
        for ch in s:
            f = _fonte_de(ch, fonte)
            if self.partes and self.partes[-1][0] == f:
                self.partes[-1][1] += ch
            else:
                self.partes.append([f, ch])
        self.w = sum(pdfmetrics.stringWidth(t, f, tam) for f, t in self.partes)
        self.a, self.d = 0.74 * tam, 0.24 * tam

    def desenhar(self, c, x, y):
        c.setFillColor(self.cor or _cor(c))
        for f, t in self.partes:
            c.setFont(f, self.tam)
            c.drawString(x, y, t)
            x += pdfmetrics.stringWidth(t, f, self.tam)


class Espaco(Caixa):
    def __init__(self, w):
        self.w = w


class Linha(Caixa):
    """Caixas lado a lado na mesma linha de base."""
    def __init__(self, itens):
        self.itens = [i for i in itens if i is not None]
        self.w = sum(i.w for i in self.itens)
        self.a = max([i.a for i in self.itens] or [0])
        self.d = max([i.d for i in self.itens] or [0])

    def desenhar(self, c, x, y):
        for i in self.itens:
            i.desenhar(c, x, y)
            x += i.w


class Fraccao(Caixa):
    def __init__(self, num, den, tam, barra=True):
        self.num, self.den, self.barra = num, den, barra
        self.eixo, folga, self.margem = 0.26 * tam, 0.14 * tam, 0.12 * tam
        self.y_num = self.eixo + folga + num.d
        self.y_den = self.eixo - folga - den.a
        self.w = max(num.w, den.w) + 2 * self.margem
        self.a, self.d = self.y_num + num.a, max(0, den.d - self.y_den)

    def desenhar(self, c, x, y):
        self.num.desenhar(c, x + (self.w - self.num.w) / 2, y + self.y_num)
        self.den.desenhar(c, x + (self.w - self.den.w) / 2, y + self.y_den)
        if self.barra:
            c.setStrokeColor(_cor(c))
            c.setLineWidth(0.6)
            c.line(x + 1, y + self.eixo, x + self.w - 1, y + self.eixo)


class Raiz(Caixa):
    def __init__(self, corpo, tam, indice=None):
        self.corpo, self.indice, self.tam = corpo, indice, tam
        self.sinal = 0.55 * tam + (max(0, indice.w - 0.25 * tam) if indice else 0)
        self.w = self.sinal + corpo.w + 0.15 * tam
        self.a, self.d = corpo.a + 0.22 * tam, corpo.d

    def desenhar(self, c, x, y):
        t = self.tam
        topo, x0 = y + self.a - 0.05 * t, x + self.sinal - 0.55 * t
        c.setStrokeColor(_cor(c))
        c.setLineWidth(0.6)
        p = c.beginPath()
        p.moveTo(x0, y + 0.3 * t)
        p.lineTo(x0 + 0.14 * t, y + 0.38 * t)
        p.lineTo(x0 + 0.3 * t, y - self.d)
        p.lineTo(x0 + 0.52 * t, topo)
        p.lineTo(x + self.w, topo)
        c.drawPath(p)
        if self.indice:
            self.indice.desenhar(c, x, y + 0.5 * t)
        self.corpo.desenhar(c, x + self.sinal, y)


class Indices(Caixa):
    def __init__(self, base, sub, sup, tam):
        self.base, self.sub, self.sup = base, sub, sup
        self.y_sup = max(0.42 * tam, base.a - 0.4 * tam) if sup else 0
        self.y_sub = -max(0.18 * tam, base.d) if sub else 0
        self.w = base.w + max(sub.w if sub else 0, sup.w if sup else 0) + 0.04 * tam
        self.a = max(base.a, self.y_sup + sup.a if sup else 0)
        self.d = max(base.d, sub.d - self.y_sub if sub else 0)

    def desenhar(self, c, x, y):
        self.base.desenhar(c, x, y)
        if self.sup:
            self.sup.desenhar(c, x + self.base.w, y + self.y_sup)
        if self.sub:
            self.sub.desenhar(c, x + self.base.w, y + self.y_sub)


class Grande(Caixa):
    """Somatório, produto, integral ou limite com os limites por cima e por baixo."""
    def __init__(self, simbolo, sub, sup):
        self.s, self.sub, self.sup = simbolo, sub, sup
        self.w = max(simbolo.w, sub.w if sub else 0, sup.w if sup else 0) + 2
        self.a = simbolo.a + (sup.a + sup.d if sup else 0)
        self.d = simbolo.d + (sub.a + sub.d if sub else 0)

    def desenhar(self, c, x, y):
        self.s.desenhar(c, x + (self.w - self.s.w) / 2, y)
        if self.sup:
            self.sup.desenhar(c, x + (self.w - self.sup.w) / 2, y + self.s.a + self.sup.d)
        if self.sub:
            self.sub.desenhar(c, x + (self.w - self.sub.w) / 2, y - self.s.d - self.sub.a)


class Barra(Caixa):
    """Traço (ou seta de vector) por cima ou por baixo."""
    def __init__(self, corpo, tam, baixo=False, marca=''):
        self.corpo, self.tam, self.baixo, self.marca = corpo, tam, baixo, marca
        self.w, self.a, self.d = corpo.w, corpo.a + (0 if baixo else 0.25 * tam), corpo.d + (0.2 * tam if baixo else 0)

    def desenhar(self, c, x, y):
        self.corpo.desenhar(c, x, y)
        yy = y - self.corpo.d - 0.1 * self.tam if self.baixo else y + self.corpo.a + 0.1 * self.tam
        c.setStrokeColor(_cor(c))
        c.setLineWidth(0.6)
        if self.marca == '^':
            c.line(x, yy, x + self.w / 2, yy + 0.12 * self.tam)
            c.line(x + self.w / 2, yy + 0.12 * self.tam, x + self.w, yy)
            return
        c.line(x, yy, x + self.w, yy)
        if self.marca == 'seta':
            c.line(x + self.w, yy, x + self.w - 3, yy + 1.8)
            c.line(x + self.w, yy, x + self.w - 3, yy - 1.8)


class Delimitado(Caixa):
    def __init__(self, abre, corpo, fecha, tam):
        self.abre, self.corpo, self.fecha, self.tam = abre, corpo, fecha, tam
        self.lado = 0.36 * tam
        self.a, self.d = max(corpo.a, 0.74 * tam) + 1, max(corpo.d, 0.24 * tam) + 1
        self.w = corpo.w + (self.lado if abre else 0) + (self.lado if fecha else 0)

    def _sinal(self, c, s, x, y):
        topo, base, meio, L_ = y + self.a, y - self.d, y + (self.a - self.d) / 2, self.lado
        c.setStrokeColor(_cor(c))
        c.setLineWidth(0.7)
        p = c.beginPath()
        if s in '()':
            a, b = (x + 0.8 * L_, x + 0.1 * L_) if s == '(' else (x + 0.2 * L_, x + 0.9 * L_)
            p.moveTo(a, topo)
            p.curveTo(b, topo - (topo - meio) * 0.5, b, base + (meio - base) * 0.5, a, base)
        elif s in '[]⌊⌋⌈⌉':
            v = x + (0.3 if s in '[⌊⌈' else 0.7) * L_
            f = x + (0.8 if s in '[⌊⌈' else 0.2) * L_
            p.moveTo(v, base)
            p.lineTo(v, topo)
            if s in '[]⌈⌉':
                p.moveTo(v, topo)
                p.lineTo(f, topo)
            if s in '[]⌊⌋':
                p.moveTo(v, base)
                p.lineTo(f, base)
        elif s in '{}':
            m, n = (x + 0.8 * L_, x + 0.2 * L_) if s == '{' else (x + 0.2 * L_, x + 0.8 * L_)
            v = (m + n) / 2
            p.moveTo(m, topo)
            p.curveTo(v, topo, v, topo, v, topo - 4)
            p.lineTo(v, meio + 3)
            p.curveTo(v, meio, v, meio, n, meio)
            p.curveTo(v, meio, v, meio, v, meio - 3)
            p.lineTo(v, base + 4)
            p.curveTo(v, base, v, base, m, base)
        else:
            for dx in ((0.3, 0.7) if s == '‖' else (0.5,)):
                p.moveTo(x + dx * L_, base)
                p.lineTo(x + dx * L_, topo)
        c.drawPath(p)

    def desenhar(self, c, x, y):
        if self.abre:
            self._sinal(c, self.abre, x, y)
            x += self.lado
        self.corpo.desenhar(c, x, y)
        if self.fecha:
            self._sinal(c, self.fecha, x + self.corpo.w, y)


class Grelha(Caixa):
    """Linhas empilhadas (sistemas, passos alinhados, matrizes)."""
    def __init__(self, linhas, tam, centrar=False):
        self.linhas, self.centrar, folga = linhas, centrar, 0.3 * tam
        n = max((len(linha) for linha in linhas), default=0)
        self.larguras = [max((l[i].w for l in linhas if i < len(l)), default=0) for i in range(n)]
        self.entre = 0.6 * tam
        self.w = sum(self.larguras) + self.entre * max(0, n - 1)
        self.alturas = [(max((c.a for c in l), default=0), max((c.d for c in l), default=0)) for l in linhas]
        total = sum(a + d for a, d in self.alturas) + folga * max(0, len(linhas) - 1)
        self.folga, self.a, self.d = folga, total / 2 + 0.26 * tam, total / 2 - 0.26 * tam

    def desenhar(self, c, x, y):
        yy = y + self.a
        for linha, (a, d) in zip(self.linhas, self.alturas):
            xx = x
            for i, cel in enumerate(linha):
                cel.desenhar(c, xx + ((self.larguras[i] - cel.w) / 2 if self.centrar else 0), yy - a)
                xx += self.larguras[i] + self.entre
            yy -= a + d + self.folga


def _antes_de_sinal(t):
    """Depois destes símbolos um «+» ou «−» é sinal do número e não uma operação."""
    if t in ('{', '(', '[', ']', '=', '<', '>', ',', ';', '&', '\\\\', '^', '_'):
        return True
    nome = t[1:] if t.startswith('\\') else ''
    return bool(nome) and (L.SIMBOLOS.get(nome) in L.RELACOES or nome in L.ESPACOS or nome == 'left')


class _Matematica:
    def __init__(self, latex):
        self.t, self.i = L._tokens(latex), 0

    def ver(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def tomar(self):
        v = self.ver()
        self.i += 1
        return v

    def grupo(self, tam):
        v = self.ver()
        if v == '{':
            self.tomar()
            return self.seq(tam, fim='}')
        return self.atomo(tam) if v is not None else Caixa()

    def texto_grupo(self):
        if self.ver() != '{':
            return self.tomar() or ''
        self.tomar()
        nivel, partes = 1, []
        while self.i < len(self.t):
            x = self.tomar()
            nivel += {'{': 1, '}': -1}.get(x, 0)
            if nivel == 0:
                break
            partes.append(x)
        return L._Analisador._juntar(partes)

    def _bruto_texto(self, latex_restante=None):
        return self.texto_grupo()

    def seq(self, tam, fim=None):
        itens = []
        while self.i < len(self.t):
            v = self.ver()
            if fim is not None and v == fim:
                self.tomar()
                break
            if v in ('&', '\\\\', '\\end', '\\right') or (fim is None and v == '}'):
                break
            itens.append(self.com_indices(self.atomo(tam), tam))
        return Linha(itens)

    def com_indices(self, base, tam):
        sub = sup = None
        while self.ver() in ('^', '_'):
            op = self.tomar()
            arg = self.grupo(tam * 0.7)
            sup, sub = (arg, sub) if op == '^' else (sup, arg)
        return Indices(base, sub, sup, tam) if sub or sup else base

    def _operador(self, s, tam, binario):
        folga = 0.2 * tam if binario else 0
        return Linha([Espaco(folga), Texto(s, tam), Espaco(folga)])

    def atomo(self, tam):
        v = self.tomar()
        if v is None:
            return Caixa()
        if v == '{':
            return self.seq(tam, fim='}')
        if v in ('^', '_'):
            self.i -= 1
            return Texto('', tam)
        if not v.startswith('\\'):
            if v.isdigit():
                while self.ver() and (self.ver().isdigit() or (self.ver() in ('.', ',') and self.i + 1 < len(self.t)
                                                               and self.t[self.i + 1].isdigit())):
                    v += self.tomar()
                return Texto(v, tam)
            anterior = self.t[self.i - 2] if self.i >= 2 else None
            binario = anterior is not None and not _antes_de_sinal(anterior)
            if v in '=<>':
                return self._operador(v, tam, True)
            if v in '+-':
                return self._operador('−' if v == '-' else '+', tam, binario)
            if v == '~':
                return Espaco(0.25 * tam)
            if v.isalpha():
                return Texto(v, tam, ITALICO)
            return Texto({"'": '′', '*': '∗'}.get(v, v), tam)
        nome = v[1:]
        if nome in ('frac', 'dfrac', 'tfrac', 'binom'):
            num, den = self.grupo(tam * 0.92), self.grupo(tam * 0.92)
            if nome == 'binom':
                return Delimitado('(', Fraccao(num, den, tam, barra=False), ')', tam)
            return Fraccao(num, den, tam)
        if nome == 'sqrt':
            indice = None
            if self.ver() == '[':
                self.tomar()
                partes = []
                while self.i < len(self.t) and self.ver() != ']':
                    partes.append(self.atomo(tam * 0.6))
                self.tomar()
                indice = Linha(partes)
            return Raiz(self.grupo(tam), tam, indice)
        if nome in ('text', 'textbf', 'textit', 'mbox', 'mathrm', 'operatorname', 'mathbf', 'mathit', 'unit', 'ce'):
            return Texto(self.texto_grupo(), tam, NEGRITO if nome in ('textbf', 'mathbf') else ROMANO)
        if nome == 'mathbb':
            s = self.texto_grupo()
            return Texto(L.CONJUNTOS.get(s, s), tam)
        if nome in ('overline', 'underline'):
            return Barra(self.grupo(tam), tam, baixo=nome == 'underline')
        if nome in L.ACENTOS:
            marca = 'seta' if nome in ('vec', 'overrightarrow') else ('^' if 'hat' in nome else '')
            return Barra(self.grupo(tam), tam, marca=marca)
        if nome in L.NARIOS or nome == 'lim':
            sub = sup = None
            while self.ver() in ('^', '_'):
                op = self.tomar()
                arg = self.grupo(tam * 0.65)
                sup, sub = (arg, sub) if op == '^' else (sup, arg)
            simbolo = Texto('lim', tam) if nome == 'lim' else Texto(L.NARIOS[nome], tam * 1.5)
            return Linha([Grande(simbolo, sub, sup), Espaco(0.1 * tam)])
        if nome in L.FUNCOES:
            return Linha([Texto(nome, tam), Espaco(0.12 * tam)])
        if nome in ('left', 'bigl', 'Bigl', 'biggl'):
            abre = self.tomar() or '.'
            corpo = self.seq(tam)
            fecha = '.'
            if self.ver() in ('\\right', '\\bigr', '\\Bigr', '\\biggr'):
                self.tomar()
                fecha = self.tomar() or '.'
            return Delimitado(L.DELIMITADORES.get(abre, abre.lstrip('\\')), corpo,
                              L.DELIMITADORES.get(fecha, fecha.lstrip('\\')), tam)
        if nome == 'begin':
            return self.ambiente(tam)
        if nome in L.GREGAS:
            return Texto(L.GREGAS[nome], tam)
        if nome in L.SIMBOLOS:
            s = L.SIMBOLOS[nome]
            if s in L.RELACOES or nome in ('pm', 'mp', 'times', 'div', 'cdot', 'cup', 'cap', 'setminus'):
                return self._operador(s, tam, True)
            return Texto(s, tam)
        if nome in L.ESPACOS:
            return Espaco(tam * {'quad': 1, 'qquad': 2, '!': 0}.get(nome, 0.25))
        if nome in ('right', 'bigr', 'Bigr', 'biggr'):
            return Caixa()
        return Texto(nome, tam)

    def ambiente(self, tam):
        nome = self.texto_grupo()
        if nome == 'array' and self.ver() == '{':
            self.texto_grupo()
        linhas, actual = [], []
        while self.i < len(self.t):
            actual.append(self.seq(tam * (0.95 if nome in L.AMBIENTES_MATRIZ else 1)))
            v = self.tomar()
            if v == '&':
                continue
            if v == '\\\\':
                linhas.append(actual)
                actual = []
                continue
            if v == '\\end':
                self.texto_grupo()
            break
        if any(c.w for c in actual):
            linhas.append(actual)
        if nome in L.AMBIENTES_MATRIZ:
            abre, fecha = L.AMBIENTES_MATRIZ[nome]
            grelha = Grelha(linhas, tam, centrar=True)
            return Delimitado(abre, grelha, fecha, tam) if abre or fecha else grelha
        grelha = Grelha(linhas, tam)
        return Delimitado('{', grelha, '', tam) if nome == 'cases' else grelha


def caixa_latex(latex, tam=12):
    latex = re.sub(r'^\$+|\$+$', '', str(latex).strip()).strip()
    m = _Matematica(latex)
    itens = []
    while m.i < len(m.t):
        if m.ver() in ('}', '&', '\\\\', '\\end', '\\right'):
            m.tomar()
            continue
        itens.append(m.seq(tam))
    return Linha(itens)


class Fluxo(Flowable):
    """Parágrafo com texto e equações. `centrar` para equações isoladas."""
    def __init__(self, texto, tam=12, fonte=ROMANO, centrar=False, cor=None, antes=0, depois=0, preso=False, linhas=None,
                 rotulo=''):
        super().__init__()
        self.tam, self.centrar, self.spaceBefore, self.spaceAfter = tam, centrar, antes, depois
        self.cor = cor
        self.keepWithNext = preso
        self._linhas_fixas = linhas
        self.palavras = [] if linhas is not None else self._palavras(texto, tam, fonte, cor)
        if rotulo:      # «Rótulo:» a negrito azul antes do texto
            self.palavras = self._palavras(rotulo, tam, NEGRITO, colors.HexColor('#1B365D')) + self.palavras

    @staticmethod
    def _palavras(texto, tam, fonte, cor):
        """Cada «palavra» é um grupo sem espaços (texto e/ou equações coladas); `None` força mudança de linha."""
        palavras, actual = [], []
        for n, linha in enumerate(str(texto).split('\n')):
            if n:
                if actual:
                    palavras.append(Linha(actual))
                    actual = []
                palavras.append(None)
            for parte in re.split(r'(\$\$.+?\$\$|\$[^$]+\$)', linha):
                if len(parte) > 2 and parte.startswith('$') and parte.endswith('$'):
                    actual.append(caixa_latex(parte, tam))
                    continue
                for pedaco in re.split(r'(\s+)', parte):
                    if pedaco.isspace():
                        if actual:
                            palavras.append(Linha(actual))
                            actual = []
                    elif pedaco:
                        actual.append(Texto(pedaco, tam, fonte, cor))
        if actual:
            palavras.append(Linha(actual))
        return palavras

    def _compor(self, largura):
        if self._linhas_fixas is not None:
            return self._linhas_fixas
        espaco = pdfmetrics.stringWidth(' ', ROMANO, self.tam)
        linhas, actual, w = [], [], 0

        def fechar():
            linhas.append(Linha(actual))

        for p in self.palavras:
            if p is None:
                fechar()
                actual, w = [], 0
                continue
            if p.w > largura:                 # equação ou palavra mais larga que a coluna: reduz para caber
                p = _Reduzida(p, largura)
            extra = p.w + (espaco if actual else 0)
            if actual and w + extra > largura:
                fechar()
                actual, w = [p], p.w
            else:
                actual += ([Espaco(espaco)] if actual else []) + [p]
                w += extra
        if actual:
            fechar()
        return linhas

    def _altura(self, linha):
        return max(linha.a + linha.d + 0.22 * self.tam, 1.5 * self.tam)

    def wrap(self, largura, altura):
        self.width = largura
        self.linhas = self._compor(largura)
        self.height = sum(self._altura(l) for l in self.linhas)
        return largura, self.height

    def split(self, largura, altura):
        self.wrap(largura, altura)
        usado = 0
        for i, linha in enumerate(self.linhas):
            usado += self._altura(linha)
            if usado > altura:
                if i == 0:
                    return []
                return [Fluxo('', self.tam, centrar=self.centrar, cor=self.cor, linhas=self.linhas[:i], antes=self.spaceBefore),
                        Fluxo('', self.tam, centrar=self.centrar, cor=self.cor, linhas=self.linhas[i:], depois=self.spaceAfter)]
        return [self]

    def draw(self):
        y = self.height
        self.canv._cor_sige = self.cor or colors.black
        for linha in self.linhas:
            h = self._altura(linha)
            base = y - h / 2 - (linha.a - linha.d) / 2
            linha.desenhar(self.canv, (self.width - linha.w) / 2 if self.centrar else 0, base)
            y -= h
        self.canv._cor_sige = colors.black


class _Reduzida(Caixa):
    def __init__(self, caixa, largura):
        self.caixa, self.k = caixa, largura / caixa.w
        self.w, self.a, self.d = largura, caixa.a * self.k, caixa.d * self.k

    def desenhar(self, c, x, y):
        c.saveState()
        c.translate(x, y)
        c.scale(self.k, self.k)
        self.caixa.desenhar(c, 0, 0)
        c.restoreState()
