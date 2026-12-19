"""
Lê os ecrãs REAIS do sistema (menus de frontend/js/app.js, páginas e módulos JS) e gera o conhecimento do Assistente:
títulos, separadores, campos, botões, colunas e janelas de cada página. Ninguém escreve isto à mão: página, botão ou campo
novo passa a ser conhecido assim que o extractor corre (em desenvolvimento, sozinho; em produção, a cada deploy).

Só biblioteca padrão (sem Django) para correr também no servidor: python3 backend/apps/assistente/extractor.py
Só entram rótulos da interface — nunca dados, código ou comentários.
"""
import json
import re
import sys
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

PASTA = Path(__file__).resolve().parent
FRONTEND = PASTA.parents[2] / 'frontend' if len(PASTA.parents) > 2 else Path('/nao-existe')
DESTINO = PASTA / 'conhecimento_ecras.json'
CAMPOS = ('seccoes', 'abas', 'campos', 'obrigatorios', 'botoes', 'colunas', 'janelas', 'notas')
LIMITE = 40

_EXPRESSAO = re.compile(r'\$\{(?:[^{}]|\{[^{}]*\})*\}')
_IP = re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b')
_ITEM = re.compile(r"\{\s*id:\s*'([a-z0-9\-]+)',\s*titulo:\s*'([^'\n]*)'(?:,\s*icone:\s*'[^']*')?(?:,\s*categoria:\s*'([^'\n]*)')?")


def _limpar(texto):
    """Texto de um rótulo: sem expressões de código, sem espaços repetidos; vazio se não sobrar uma palavra."""
    t = _EXPRESSAO.sub(' ', unescape(texto or ''))
    t = re.sub(r'\s+', ' ', t).replace('( )', '').strip(' \t\r\n:·|-–—+\'"`,;[]/\\')
    t = re.sub(r'(?<=[A-Za-zÀ-ÿ]) 0(?= ·|$)', '', t)         # contadores ainda a zero ("Sem área 0")
    if t.count('(') > t.count(')'):
        t = t[:t.rfind('(')].rstrip()
    if t.startswith('(') and t.endswith(')'):
        t = t[1:-1]
    t = t.replace(' .º', ' n.º')
    if len(t) < 2 or len(t) > 220 or t[:1].isdigit() and ' MZN' in t or not re.search(r'[A-Za-zÀ-ÿ]{2}', t):
        return ''
    if any(x in t for x in ('${', '=>', '===', "' +", "+ '", '&&', '||', '</', 'function', '/api/')) or _IP.search(t):
        return ''
    return t


def _guardar(ecra, campo, texto):
    t = _limpar(texto)
    if not t:
        return
    if campo == 'campos' and '*' in t:
        t = t.replace('*', '').strip()
        _guardar(ecra, 'obrigatorios', t)
    t = t.replace('*', '').strip()
    lista = ecra[campo]
    if t and len(lista) < LIMITE and t.lower() not in (x.lower() for x in lista):
        lista.append(t)


class _Leitor(HTMLParser):
    """Recolhe o texto dos elementos que o utilizador vê como nomes: títulos, rótulos, botões, separadores, colunas."""

    def __init__(self, ecra):
        super().__init__(convert_charrefs=True)
        self.ecra = ecra
        self.pilha = []             # [etiqueta, campo, [texto], título alternativo]

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get('class') or '').split()
        campo = None
        if 'modal-title' in classes:
            campo = 'janelas'
        elif 'nav-link' in classes:
            campo = 'abas'
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            campo = 'seccoes'
        elif tag == 'label':
            campo = 'campos'
        elif tag == 'button' or (tag == 'a' and 'btn' in classes):
            campo = 'botoes'
        elif tag == 'th':
            campo = 'colunas'
        elif 'form-text' in classes or 'alert' in classes:
            campo = 'notas'
        if campo:
            self.pilha.append([tag, campo, [], a.get('title') or ''])

    def handle_endtag(self, tag):
        for i in range(len(self.pilha) - 1, -1, -1):
            if self.pilha[i][0] == tag:
                _t, campo, partes, titulo = self.pilha.pop(i)
                texto = ' '.join(partes)
                _guardar(self.ecra, campo, texto if _limpar(texto) else titulo)
                return

    def handle_data(self, data):
        for item in self.pilha:
            item[2].append(data)


_NO_JS = re.compile(r'<(h[1-6]|label|button|th)\b([^<>]*)>((?:(?!</?\1\b).){0,400}?)</\1>', re.S)


def _ler_js(codigo, ecra):
    """Rótulos que o módulo desenha por código (botões, campos e colunas dentro de texto modelo)."""
    for m in _NO_JS.finditer(codigo):
        tag, atributos, dentro = m.group(1), m.group(2), m.group(3)
        dentro = re.sub(r'<[^<>]*>', ' ', _EXPRESSAO.sub(' ', dentro))
        if not _limpar(dentro):
            alternativo = re.search(r'title="([^"$]+)"', atributos)
            dentro = alternativo.group(1) if alternativo else ''
        campo = {'label': 'campos', 'button': 'botoes', 'th': 'colunas'}.get(tag, 'seccoes')
        if 'modal-title' in atributos:
            campo = 'janelas'
        elif 'nav-link' in atributos:
            campo = 'abas'
        _guardar(ecra, campo, dentro)


def _bloco(texto, inicio, fim='\n};'):
    i = texto.find(inicio)
    return texto[i:texto.find(fim, i)] if i >= 0 else ''


def gerar(frontend=None):
    """Conhecimento extraído do frontend, ou None se o frontend não estiver disponível (contentor de produção)."""
    frontend = Path(frontend) if frontend else FRONTEND
    app = frontend / 'js' / 'app.js'
    if not app.exists():
        return None
    js = app.read_text(encoding='utf-8', errors='replace')
    mapa = dict(re.findall(r"(\w+): '(painel-[a-z]+)'", _bloco(js, 'const MAPA_PAINEIS = {')))
    proprios = {p: re.findall(r"'([a-z0-9\-]+)'", ids)
                for p, ids in re.findall(r"'(painel-[a-z]+)': \[(.*?)\]", _bloco(js, 'const ARQUIVOS_PROPRIOS = {', '};'))}
    titulos = {}
    menus = _bloco(js, 'const MENUS_POR_PAINEL = {')
    for painel, itens in re.findall(r"'(painel-[a-z]+)': \[(.*?)\n  \]", menus, re.S):
        for vid, titulo, categoria in _ITEM.findall(itens):
            titulos.setdefault(vid, {})[painel] = [titulo, categoria]
    for vid, titulo, categoria in _ITEM.findall(js):      # entradas acrescentadas por código depois dos menus
        titulos.setdefault(vid, {}).setdefault('*', [titulo, categoria])

    ecras = {}
    ficheiros = sorted((frontend / 'pages').glob('*/*.html')) + sorted((frontend / 'js' / 'modules').glob('*/*.js'))
    for f in ficheiros:
        chave = f'{f.parent.name}/{f.stem}'
        ecra = ecras.setdefault(chave, {c: [] for c in CAMPOS})
        texto = f.read_text(encoding='utf-8-sig', errors='replace')
        if f.suffix == '.html':
            leitor = _Leitor(ecra)
            leitor.feed(re.sub(r'<(script|style)\b.*?</\1>', ' ', texto, flags=re.S))
            leitor.close()
        else:
            _ler_js(texto, ecra)
    ecras = {k: {c: v for c, v in e.items() if v} for k, e in sorted(ecras.items()) if any(e.values())}
    return {'mapa_paineis': mapa, 'proprios': proprios, 'titulos': dict(sorted(titulos.items())), 'ecras': ecras}


def gravar(frontend=None, destino=None):
    dados = gerar(frontend)
    if not dados or not dados['titulos']:
        return None
    destino = Path(destino) if destino else DESTINO
    provisorio = destino.with_suffix('.tmp')
    provisorio.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    provisorio.replace(destino)         # o sistema em execução nunca lê um ficheiro meio escrito
    return dados


if __name__ == '__main__':
    resultado = gravar()
    if resultado is None:
        print('Conhecimento do Assistente: frontend/js/app.js não encontrado; nada gerado.')
        sys.exit(1)
    print(f'Conhecimento do Assistente: {len(resultado["titulos"])} páginas do menu, {len(resultado["ecras"])} ecrãs lidos.')
