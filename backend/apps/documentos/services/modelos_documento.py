"""Modelos de documentos importados pela escola (Word ou PDF), com detecção automática dos campos.

A escola escolhe, por documento, entre o modelo AUTOMÁTICO do SIGEIMA e o seu próprio ficheiro. No ficheiro importado
os campos são reconhecidos por, pela ordem:
  1. marcadores  {{nome_completo}}  «Nome do aluno»  [[turma]]
  2. etiquetas seguidas de espaço em branco  «Nome: ______»  «Turma:»
  3. tabelas: célula com a etiqueta e a célula ao lado vazia; tabela de disciplinas (cabeçalho «Disciplina»)
  4. campos de formulário (PDF)
Só entram dados reais: um campo sem registo fica em branco para preencher à mão.
"""
import copy
import datetime
import io
import re
import unicodedata
import zipfile

from django.utils import timezone

from .area_aluno import area_do_aluno
from .numero_extenso import _inteiro_para_extenso, numero_para_extenso_meticais
from .regras_medias import limite_positiva, nota_numerica

TAMANHO_MAXIMO = 5 * 1024 * 1024
PAGINAS_MAXIMAS = 10

TIPOS = {
    'MATRICULA': 'Boletim de Matrícula',
    'FICHA': 'Ficha do Aluno',
    'RECIBO': 'Recibo de Pagamento',
    'DECLARACAO': 'Declaração com Notas',
    'CERTIFICADO': 'Certificado de Habilitações',
}
TIPOS_COM_DISCIPLINAS = ('MATRICULA', 'FICHA', 'DECLARACAO', 'CERTIFICADO')

# (chave, rótulo, sinónimos sem acentos). «n» vale por n, n.º, nº e «número».
_CAMPOS_ALUNO = (
    ('nome_completo', 'Nome completo', ('nome completo', 'nome do aluno', 'nome do(a) aluno(a)', 'nome do estudante', 'nome do candidato', 'nome')),
    ('nome', 'Nome próprio', ('nome proprio',)),
    ('apelido', 'Apelido', ('apelido',)),
    ('codigo_aluno', 'Número de matrícula / código do aluno', ('n de matricula', 'matricula n', 'codigo do aluno', 'codigo de aluno', 'n do aluno', 'n de processo', 'processo n', 'matricula')),
    ('data_nascimento', 'Data de nascimento', ('data de nascimento', 'data nascimento', 'nascido em', 'nascido(a) em')),
    ('idade', 'Idade', ('idade',)),
    ('genero', 'Género', ('genero', 'sexo')),
    ('tipo_documento', 'Tipo de documento de identificação', ('tipo de documento',)),
    ('numero_documento', 'Número do documento (BI, DIRE, passaporte)', ('documento de identificacao', 'bilhete de identidade n', 'bilhete de identidade', 'n do bi', 'bi n', 'bi/dire', 'bi', 'n do documento')),
    ('nuit', 'NUIT', ('nuit',)),
    ('pai', 'Nome do pai', ('nome do pai', 'filiacao pai', 'pai', 'filho de')),
    ('mae', 'Nome da mãe', ('nome da mae', 'filiacao mae', 'mae')),
    ('naturalidade', 'Naturalidade', ('naturalidade', 'natural de', 'local de nascimento')),
    ('distrito', 'Distrito', ('distrito',)),
    ('provincia', 'Província', ('provincia',)),
    ('morada', 'Morada / residência', ('morada', 'residencia', 'endereco')),
    ('deficiencia', 'Tipo de Deficiência', ('tipo de deficiencia', 'deficiencia', 'necessidade educativa especial')),
    ('nacionalidade', 'Nacionalidade', ('nacionalidade',)),
    ('ultima_escola', 'Última escola frequentada', ('ultima escola frequentada', 'escola de proveniencia', 'escola anterior', 'ultima escola')),
    ('ultima_escola_ano', 'Ano na última escola', ('ano na ultima escola', 'ano da ultima escola', 'ano em que frequentou')),
    ('documentos_processo', 'Documentação do processo individual entregue', ('documentacao do processo individual entregue', 'documentacao do processo individual', 'documentos entregues', 'documentacao entregue')),
    ('orfandade', 'Orfandade', ('orfandade',)),
    ('repetente', 'Repetente', ('repetente',)),
    ('parentesco', 'Parentesco do encarregado', ('grau de parentesco', 'parentesco do encarregado', 'parentesco')),
    ('profissao_encarregado', 'Profissão do encarregado', ('profissao do encarregado de educacao', 'profissao do encarregado')),
    ('encarregado', 'Encarregado de Educação', ('nome do encarregado de educacao', 'encarregado de educacao', 'nome do encarregado', 'encarregado')),
    ('contacto_encarregado', 'Contacto do encarregado', ('contacto do encarregado de educacao', 'contacto do encarregado', 'telefone do encarregado', 'contacto', 'telefone', 'telemovel')),
    ('classe', 'Classe', ('classe a frequentar', 'classe que frequenta', 'classe')),
    ('area', 'Secção / Área', ('area de estudo', 'area de estudos', 'seccao/area', 'seccao', 'area')),
    ('turma', 'Turma', ('turma',)),
    ('turno', 'Turno', ('turno',)),
    ('sala', 'Sala', ('sala',)),
    ('ano_lectivo', 'Ano lectivo', ('ano lectivo', 'ano letivo', 'ano escolar')),
    ('escola', 'Nome da escola', ('nome da escola', 'estabelecimento de ensino', 'instituicao de ensino', 'instituicao', 'escola')),
    ('data_matricula', 'Data da matrícula', ('data de matricula', 'data da matricula', 'data de inscricao')),
    ('data_emissao', 'Data de emissão', ('data de emissao', 'data')),
)
_CAMPOS_RECIBO = (
    ('numero_recibo', 'Número do recibo', ('recibo n', 'n do recibo')),
    ('valor', 'Valor pago', ('valor pago', 'valor liquidado', 'valor', 'quantia', 'importancia')),
    ('valor_extenso', 'Valor por extenso', ('valor por extenso', 'quantia por extenso', 'por extenso', 'extenso')),
    ('mes_referencia', 'Mês de referência', ('mes de referencia', 'referente ao mes de', 'mes')),
    ('descricao', 'Descrição do serviço', ('descricao do servico', 'descricao', 'referente a')),
    ('metodo_pagamento', 'Forma de pagamento', ('forma de pagamento', 'metodo de pagamento')),
    ('data_pagamento', 'Data do pagamento', ('data de pagamento', 'data do pagamento', 'data de confirmacao')),
    ('estado', 'Estado do pagamento', ('estado', 'situacao')),
)
_CAMPOS_NOTAS = (
    ('media_global', 'Média global', ('media global', 'media final', 'media')),
    ('resultado', 'Resultado', ('resultado final', 'resultado', 'situacao')),
    ('codigo_autenticidade', 'Código de autenticidade', ('codigo de autenticidade', 'codigo de verificacao')),
    ('director', 'Nome do Director (só por marcador)', ()),
)


def campos_do_tipo(tipo):
    if tipo == 'RECIBO':
        return _CAMPOS_ALUNO + _CAMPOS_RECIBO
    if tipo in ('DECLARACAO', 'CERTIFICADO'):
        return _CAMPOS_ALUNO + _CAMPOS_NOTAS
    return _CAMPOS_ALUNO


# ------------------------------------------------------------------ reconhecimento de texto
def _normalizar(texto):
    """Minúsculas e sem acentos, MANTENDO o comprimento (os índices servem no texto original)."""
    saida = []
    for c in texto:
        base = unicodedata.normalize('NFD', c)[0].lower()
        saida.append(base[0] if base else c)
    return ''.join(saida)


def _regex_sinonimo(sinonimo):
    partes = []
    for palavra in sinonimo.split():
        partes.append(r'(?:n\.?\s?[º°o]\.?|n\.|n|numero|num\.?)' if palavra == 'n' else re.escape(palavra))
    return r'\s+'.join(partes)


_SUFIXO = r'(?:\s+d[oa](?:\(a\))?\s+(?:aluno|aluna|estudante|candidato)(?:\(a\))?)?(?:\s*\([^)]{0,30}\))?'
_BRANCO = re.compile(r'\s*((?:_{2,}|\.{3,}|…+)(?:[\s/\-]*(?:_+|\.{2,}|…+))*)')
_MARCADOR = re.compile(r'\{\{\s*([^{}]{1,60}?)\s*\}\}|\[\[\s*([^\[\]]{1,60}?)\s*\]\]|«\s*([^«»]{1,60}?)\s*»')
# linhas de assinatura («O Director: ____») ficam por preencher e não contam como campo em falta
_ASSINATURA = re.compile(r'assinatura|^[oa]\s+(director|directora|secretaria|chefe|encarregado|aluno|professor)')
_DESCONHECIDO = re.compile(r'([A-Za-zÀ-ÿ][^:_|…\t\n]{1,38}?)\s*:\s*(?:_{3,}|\.{4,}|…)')


def campo_por_nome(nome, tipo):
    """Chave do campo a partir de um marcador ou nome de campo de formulário; None se não for conhecido."""
    alvo = ' '.join(_normalizar(str(nome or '')).replace('_', ' ').replace('.', ' ').split()).strip(' :')
    if not alvo:
        return None
    for chave, rotulo, sinonimos in campos_do_tipo(tipo):
        if alvo in (chave.replace('_', ' '), ' '.join(_normalizar(rotulo).replace('.', ' ').split())):
            return chave
        if any(re.fullmatch(_regex_sinonimo(s), alvo) for s in sinonimos):
            return chave
    return None


def _campo_de_celula(texto, tipo):
    """A célula é só a etiqueta de um campo? («Nome do Pai», «Turma:»)."""
    alvo = ' '.join(_normalizar(texto or '').split()).rstrip(' :').strip()
    if not alvo or len(alvo) > 60:
        return None
    for chave, _, sinonimos in campos_do_tipo(tipo):
        if any(re.fullmatch(_regex_sinonimo(s) + _SUFIXO, alvo) for s in sinonimos):
            return chave
    return None


def encontrar_campos(texto, tipo):
    """Devolve ([(inicio, fim, chave, e_marcador, inicio_da_etiqueta)], [etiquetas não reconhecidas]) de uma linha."""
    norm = _normalizar(texto)
    achados, ocupados, desconhecidos = [], [], []

    for m in _MARCADOR.finditer(texto):
        nome = next(g for g in m.groups() if g is not None)
        chave = campo_por_nome(nome, tipo)
        if chave:
            achados.append((m.start(), m.end(), chave, True, m.start()))
            ocupados.append((m.start(), m.end()))
        elif not m.group(0).startswith('«'):   # «aspas» normais do português não são marcadores
            desconhecidos.append(m.group(0))

    candidatos = []
    for chave, _, sinonimos in campos_do_tipo(tipo):
        for s in sinonimos:
            padrao = rf'(?<![a-z0-9])(?:{_regex_sinonimo(s)}){_SUFIXO}(?P<sep>\s*:|(?=\s*(?:_{{2,}}|\.{{4,}}|…)))'
            candidatos.extend((m.start(), m.end(), m.group('sep'), chave) for m in re.finditer(padrao, norm))
    candidatos.sort(key=lambda c: (c[0], -(c[1] - c[0])))

    etiquetas, fim_anterior = [], 0
    for ini, fim, sep, chave in candidatos:
        if ini < fim_anterior or any(a <= ini < b for a, b in ocupados):
            continue
        antes = norm[:ini]
        no_limite = (not antes.strip() or antes.endswith('\t') or antes.endswith('  ')
                     or re.search(r'[:;,.|_…)\]\-–—/\d]\s*$', antes))
        em_frase = ':' not in sep and re.search(r'(?<![a-z])(a|o|na|no|da|do|de|em)\s+$', antes)
        if not (no_limite or em_frase):
            continue
        etiquetas.append((ini, fim, ':' in sep, chave))
        fim_anterior = fim

    for i, (ini, fim, com_dois_pontos, chave) in enumerate(etiquetas):
        proximo = etiquetas[i + 1][0] if i + 1 < len(etiquetas) else len(texto)
        resto = texto[fim:proximo]
        branco = _BRANCO.match(resto)
        if branco:
            achados.append((fim + branco.start(1), fim + branco.end(1), chave, False, ini))
        elif com_dois_pontos and not resto.strip():
            achados.append((fim, fim, chave, False, ini))

    for m in _DESCONHECIDO.finditer(texto):
        if any(not (m.end() <= a or m.start() >= b) for a, b, _, _, _ in achados):
            continue
        nome = m.group(1).strip(' .-–0123456789)')
        if nome and not _ASSINATURA.search(_normalizar(nome)):
            desconhecidos.append(nome)

    return sorted(achados), desconhecidos


# ------------------------------------------------------------------ disciplinas
def _coluna_de_disciplinas(cabecalho):
    t = ' '.join(_normalizar(cabecalho or '').split())
    if not t:
        return None
    if 'disciplina' in t:
        return 'nome'
    if re.match(r'^(n\.?\s?[º°o]?\.?|ordem)$', t):
        return 'numero'
    if t.startswith('codigo'):
        return 'codigo'
    for i in ('1', '2', '3'):
        if re.search(rf'{i}\s*[º°o.]*\s*(trim|t\b)', t) or t == f't{i}':
            return f't{i}'
    if 'extenso' in t:
        return 'extenso'
    if 'carga' in t:
        return 'carga'
    if any(p in t for p in ('media', 'nota', 'classificacao', 'valores', 'mfd', 'final')):
        return 'media_anual'
    if any(p in t for p in ('situacao', 'resultado', 'obs')):
        return 'situacao'
    return None


def _texto_da_nota(valor):
    n = nota_numerica(valor)
    if n is None:
        return ''
    return str(int(n)) if n == int(n) else f'{n:.1f}'.replace('.', ',')


def _valor_da_disciplina(disciplina, coluna, numero):
    """(texto, é negativa)"""
    if coluna == 'numero':
        return str(numero), False
    if coluna in ('t1', 't2', 't3', 'media_anual'):
        n = nota_numerica(disciplina.get(coluna))
        return _texto_da_nota(n), n is not None and n < limite_positiva()
    if coluna == 'extenso':
        n = nota_numerica(disciplina.get('media_anual'))
        if n is None or n != int(n):
            return '', False
        return _inteiro_para_extenso(int(n)).capitalize(), n < limite_positiva()
    return str(disciplina.get(coluna) or ''), False


def _emparelhar(nome_na_linha, disciplinas):
    from .pdf_service import match_disciplina
    return next((d for d in disciplinas if match_disciplina(nome_na_linha, d.get('nome', ''))), None)


# ------------------------------------------------------------------ Word
def _abrir_docx(dados):
    import docx
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            if sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:
                raise ValueError('O ficheiro Word é demasiado grande depois de descomprimido.')
        documento = docx.Document(io.BytesIO(dados))
    except ValueError:
        raise
    except Exception:
        raise ValueError('Não foi possível abrir o ficheiro Word. Guarde-o como .docx e tente de novo.')
    # Ligações externas (imagens remotas, modelos anexos) não são seguidas na conversão para PDF
    for parte in documento.part.package.iter_parts():
        for rid, rel in list(parte.rels.items()):
            if rel.is_external and not rel.reltype.endswith('/hyperlink'):
                del parte.rels[rid]
    return documento


def _raizes(documento):
    yield documento.element.body
    vistos = set()
    for seccao in documento.sections:
        for bloco in (seccao.header, seccao.footer, seccao.first_page_header, seccao.first_page_footer,
                      seccao.even_page_header, seccao.even_page_footer):
            if not bloco.is_linked_to_previous and id(bloco._element) not in vistos:
                vistos.add(id(bloco._element))
                yield bloco._element


def _pecas(paragrafo):
    """[(elemento, texto, inicio)] do parágrafo, sem entrar nas caixas de texto que ele contenha."""
    from docx.oxml.ns import qn
    pecas, pos = [], 0
    for el in paragrafo.iter(qn('w:t'), qn('w:tab'), qn('w:br')):
        if el.tag != qn('w:t') and el.getparent().tag != qn('w:r'):
            continue   # definição de tabulação, não é texto
        if next(el.iterancestors(qn('w:p')), None) is not paragrafo:
            continue
        texto = (el.text or '') if el.tag == qn('w:t') else ('\t' if el.tag == qn('w:tab') else '\n')
        pecas.append((el, texto, pos))
        pos += len(texto)
    return pecas


def _texto_do_elemento(elemento):
    from docx.oxml.ns import qn
    return '\n'.join(''.join(t for _, t, _ in _pecas(p)) for p in elemento.iter(qn('w:p')))


def _novo_run(texto, origem=None, negativa=False):
    """Run com o tipo de letra da origem (sem negrito); Times New Roman quando a origem não o define."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    run = OxmlElement('w:r')
    rpr = None
    if origem is not None and origem.find(qn('w:rPr')) is not None:
        rpr = copy.deepcopy(origem.find(qn('w:rPr')))
        for nome in ('w:b', 'w:bCs', 'w:caps', 'w:vanish'):
            for el in rpr.findall(qn(nome)):
                rpr.remove(el)
    if rpr is None:
        rpr = OxmlElement('w:rPr')
    if rpr.find(qn('w:rFonts')) is None and origem is None:
        fontes = OxmlElement('w:rFonts')
        for atributo in ('w:ascii', 'w:hAnsi', 'w:cs'):
            fontes.set(qn(atributo), 'Times New Roman')
        rpr.insert(0, fontes)
    if negativa:
        for el in rpr.findall(qn('w:color')):
            rpr.remove(el)
        cor = OxmlElement('w:color')
        cor.set(qn('w:val'), 'C00000')
        rpr.append(cor)
    run.append(rpr)
    t = OxmlElement('w:t')
    t.text = texto
    t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    run.append(t)
    return run


def _substituir(paragrafo, inicio, fim, valor):
    """Troca [inicio, fim) do texto do parágrafo por `valor`, sem mexer na formatação do resto."""
    from docx.oxml.ns import qn
    pecas = _pecas(paragrafo)
    if inicio == fim:   # inserção logo a seguir à etiqueta
        for el, texto, pos in pecas:
            if pos < inicio <= pos + len(texto):
                run = el.getparent()
                if el.tag == qn('w:t') and inicio < pos + len(texto):
                    el.text = texto[:inicio - pos] + ' ' + valor + texto[inicio - pos:]
                    el.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                else:
                    run.addnext(_novo_run(' ' + valor, run))
                return
        paragrafo.append(_novo_run(valor))
        return
    colocado = False
    for el, texto, pos in pecas:
        if pos + len(texto) <= inicio or pos >= fim:
            continue
        novo = texto[:max(inicio - pos, 0)] + ('' if colocado else valor) + texto[max(fim - pos, 0):]
        if el.tag == qn('w:t'):
            el.text = novo
            el.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            colocado = True
        elif not colocado:
            run = el.getparent()
            el.addprevious(_novo_run(novo).find(qn('w:t')))
            run.remove(el)
            colocado = True
        else:
            el.getparent().remove(el)


def _escrever_celula(celula, texto, referencia=None, negativa=False):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    paragrafos = celula.findall(qn('w:p'))
    if not paragrafos:
        paragrafos = [OxmlElement('w:p')]
        celula.append(paragrafos[0])
    alvo = paragrafos[0]
    origem = next(iter(alvo.findall(qn('w:r'))), None)
    if origem is None and referencia is not None:
        origem = next(iter(referencia.iter(qn('w:r'))), None)
    for el in list(alvo):
        if el.tag in (qn('w:r'), qn('w:hyperlink')):
            alvo.remove(el)
    alvo.append(_novo_run(texto, origem, negativa))


def _tabela_de_disciplinas(tabela):
    """(índice da linha de cabeçalho, {índice da célula: coluna}) ou None."""
    from docx.oxml.ns import qn
    for i, linha in enumerate(tabela.findall(qn('w:tr'))):
        textos = [_texto_do_elemento(c).strip() for c in linha.findall(qn('w:tc'))]
        colunas = {j: _coluna_de_disciplinas(t) for j, t in enumerate(textos)}
        colunas = {j: c for j, c in colunas.items() if c}
        if 'nome' in colunas.values() and len(colunas) >= 2 and all(len(t) <= 40 for t in textos):
            return i, colunas
    return None


def _preencher_tabela_docx(tabela, inicio, colunas, disciplinas):
    from docx.oxml.ns import qn
    linhas = tabela.findall(qn('w:tr'))[inicio + 1:]
    if not linhas or disciplinas is None:
        return
    col_nome = next(j for j, c in colunas.items() if c == 'nome')
    celulas = lambda l: l.findall(qn('w:tc'))

    def nome_de(linha):
        cs = celulas(linha)
        texto = _texto_do_elemento(cs[col_nome]).strip() if col_nome < len(cs) else ''
        return '' if _normalizar(texto) in ('', 'disciplina') or not texto.strip('_. ') else texto

    def preencher(linha, disciplina, numero, so_vazias=False):
        cs = celulas(linha)
        for j, coluna in colunas.items():
            if j >= len(cs) or (so_vazias and _texto_do_elemento(cs[j]).strip('_. \n')):
                continue
            texto, negativa = _valor_da_disciplina(disciplina, coluna, numero)
            _escrever_celula(cs[j], texto, linha, negativa)

    impressas = [(l, nome_de(l)) for l in linhas if nome_de(l)]
    if impressas:   # a escola já escreveu as disciplinas no modelo: preenchem-se só as notas
        for numero, (linha, nome) in enumerate(impressas, 1):
            disciplina = _emparelhar(nome, disciplinas)
            if disciplina:
                preencher(linha, disciplina, numero, so_vazias=True)
        return

    modelo = copy.deepcopy(linhas[-1])
    while len(linhas) < len(disciplinas):
        nova = copy.deepcopy(modelo)
        linhas[-1].addnext(nova)
        linhas.append(nova)
    for numero, (linha, disciplina) in enumerate(zip(linhas, disciplinas), 1):
        preencher(linha, disciplina, numero)
    for linha in linhas[max(len(disciplinas), 1):]:
        if not _texto_do_elemento(linha).strip('_. \n0123456789'):
            tabela.remove(linha)


def preencher_docx(dados, tipo, valores, disciplinas=None):
    """Devolve (docx preenchido, campos encontrados, etiquetas não reconhecidas, tem tabela de disciplinas)."""
    from docx.oxml.ns import qn
    documento = _abrir_docx(dados)
    achados, desconhecidos, tem_tabela = [], [], False

    for raiz in _raizes(documento):
        tratados = set()
        for tabela in list(raiz.iter(qn('w:tbl'))):
            disciplinas_aqui = _tabela_de_disciplinas(tabela) if tipo in TIPOS_COM_DISCIPLINAS else None
            if disciplinas_aqui:
                tem_tabela = True
                _preencher_tabela_docx(tabela, *disciplinas_aqui, disciplinas)
                tratados.update(tabela.iter(qn('w:p')))
                continue
            for linha in tabela.findall(qn('w:tr')):
                celulas = linha.findall(qn('w:tc'))
                for rotulo, alvo in zip(celulas, celulas[1:]):
                    chave = _campo_de_celula(_texto_do_elemento(rotulo), tipo)
                    if chave and not _texto_do_elemento(alvo).strip('_.… \n\t'):
                        achados.append(chave)
                        tratados.update(rotulo.iter(qn('w:p')))
                        tratados.update(alvo.iter(qn('w:p')))
                        if valores.get(chave):
                            _escrever_celula(alvo, valores[chave], rotulo)

        for paragrafo in list(raiz.iter(qn('w:p'))):
            if paragrafo in tratados:
                continue
            texto = ''.join(t for _, t, _ in _pecas(paragrafo))
            if not texto.strip():
                continue
            campos, novos = encontrar_campos(texto, tipo)
            desconhecidos.extend(novos)
            for inicio, fim, chave, marcador, _ in reversed(campos):
                achados.append(chave)
                valor = valores.get(chave) or ('__________' if marcador else '')
                if valor:
                    _substituir(paragrafo, inicio, fim, valor)

    saida = io.BytesIO()
    documento.save(saida)
    return saida.getvalue(), list(dict.fromkeys(achados)), list(dict.fromkeys(desconhecidos))[:20], tem_tabela


# ------------------------------------------------------------------ PDF
def _linhas_da_pagina(pagina):
    """Linhas lógicas [(baseline, [(caracter, x0, x1, tamanho)])]; junta os pedaços que estão à mesma altura."""
    import pymupdf
    pedacos = []
    for bloco in pagina.get_text('rawdict', flags=pymupdf.TEXT_PRESERVE_WHITESPACE).get('blocks', []):
        for linha in bloco.get('lines', []):
            if abs(linha.get('dir', (1, 0))[1]) > 0.01:
                continue
            chars = [(c['c'], c['bbox'][0], c['bbox'][2], span['size'], c['origin'][1])
                     for span in linha['spans'] for c in span['chars']]
            if chars:
                pedacos.append((chars[0][4], chars[0][1], chars))
    pedacos.sort(key=lambda p: (p[0], p[1]))

    grupos = []
    for base, x0, chars in pedacos:
        if grupos and abs(grupos[-1][0] - base) <= 2.0:
            grupos[-1][1].append((x0, chars))
        else:
            grupos.append((base, [(x0, chars)]))

    linhas = []
    for base, partes in grupos:
        juntos = []
        for _, chars in sorted(partes, key=lambda p: p[0]):
            if juntos:
                anterior = juntos[-1]
                folga = chars[0][1] - anterior[2]
                if folga > 1 and not anterior[0].isspace() and not chars[0][0].isspace():
                    for i in range(2 if folga > anterior[3] * 0.8 else 1):
                        juntos.append((' ', anterior[2], chars[0][1], anterior[3]))
            juntos.extend(c[:4] for c in chars)
        linhas.append((base, juntos))
    return linhas


def _escrever_pdf(pagina, x, base, texto, tamanho, largura, negativa=False):
    import pymupdf
    texto = str(texto).replace('—', '-').replace('–', '-')
    tamanho = min(max(tamanho, 8), 12)
    comprimento = pymupdf.get_text_length(texto, fontname='tiro', fontsize=tamanho)
    if comprimento > largura > 0:
        tamanho = max(6, tamanho * largura / comprimento)
    pagina.insert_text((x, base), texto, fontname='tiro', fontsize=tamanho,
                       color=(0.75, 0, 0) if negativa else (0, 0, 0))


def _tabelas_da_pagina(pagina):
    try:
        return pagina.find_tables().tables
    except Exception:
        return []


def _preencher_tabela_pdf(pagina, tabela, textos, inicio, colunas, disciplinas):
    col_nome = next(j for j, c in colunas.items() if c == 'nome')
    linhas = list(range(inicio + 1, len(textos)))
    if disciplinas is None or not linhas:
        return
    nome_de = lambda i: (textos[i][col_nome] or '').strip('_. \n') if col_nome < len(textos[i]) else ''
    impressas = [i for i in linhas if nome_de(i) and _normalizar(nome_de(i)) != 'disciplina']
    if impressas:
        pares = [(i, _emparelhar(nome_de(i), disciplinas)) for i in impressas]
    else:
        if len(linhas) < len(disciplinas):
            raise ValueError(f'A tabela do modelo PDF tem {len(linhas)} linhas e há {len(disciplinas)} disciplinas. '
                             'Importe o modelo em Word (as linhas são acrescentadas sozinhas) ou aumente a tabela.')
        pares = list(zip(linhas, disciplinas))
    for numero, (i, disciplina) in enumerate(pares, 1):
        if not disciplina:
            continue
        for j, coluna in colunas.items():
            celulas = tabela.rows[i].cells
            if j >= len(celulas) or celulas[j] is None or (textos[i][j] or '').strip('_. \n'):
                continue
            texto, negativa = _valor_da_disciplina(disciplina, coluna, numero)
            if texto:
                x0, y0, x1, y1 = celulas[j]
                _escrever_pdf(pagina, x0 + 3, (y0 + y1) / 2 + 3, texto, 10, x1 - x0 - 6, negativa)


def preencher_pdf(dados, tipo, valores, disciplinas=None):
    """Devolve (pdf preenchido, campos encontrados, etiquetas não reconhecidas, tem tabela de disciplinas)."""
    import pymupdf
    try:
        documento = pymupdf.open(stream=dados, filetype='pdf')
        if documento.needs_pass:
            raise ValueError('O PDF está protegido por palavra-passe. Importe uma cópia sem protecção.')
    except ValueError:
        raise
    except Exception:
        raise ValueError('Não foi possível abrir o PDF.')
    if len(documento) > PAGINAS_MAXIMAS:
        raise ValueError(f'O modelo tem {len(documento)} páginas; o máximo é {PAGINAS_MAXIMAS}.')

    achados, desconhecidos, tem_tabela = [], [], False
    tem_texto = tem_formulario = False
    for pagina in documento:
        if pagina.rotation:
            pagina.remove_rotation()
        for campo in list(pagina.widgets() or []):
            tem_formulario = True
            chave = campo_por_nome(campo.field_name, tipo)
            if not chave:
                desconhecidos.append(campo.field_name)
            elif campo.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT:
                achados.append(chave)
                campo.field_value = valores.get(chave) or ''
                campo.update()

        linhas = _linhas_da_pagina(pagina)
        tem_texto = tem_texto or any(''.join(c[0] for c in chars).strip() for _, chars in linhas)
        usadas = []   # áreas das tabelas já tratadas: não voltam a ser lidas como linhas de texto
        escritas = []   # (x, base, valor, tamanho, largura)
        por_preencher = []

        for tabela in _tabelas_da_pagina(pagina):
            textos = tabela.extract()
            cabecalho = None
            if tipo in TIPOS_COM_DISCIPLINAS:
                for i, linha in enumerate(textos):
                    colunas = {j: _coluna_de_disciplinas(t) for j, t in enumerate(linha)}
                    colunas = {j: c for j, c in colunas.items() if c}
                    if 'nome' in colunas.values() and len(colunas) >= 2 and all(len(t or '') <= 40 for t in linha):
                        cabecalho = (i, colunas)
                        break
            if cabecalho:
                tem_tabela = True
                usadas.append(pymupdf.Rect(tabela.bbox))
                por_preencher.append((tabela, textos, *cabecalho))
                continue
            for i, linha in enumerate(textos):
                celulas = tabela.rows[i].cells
                for j in range(len(linha) - 1):
                    chave = _campo_de_celula(linha[j], tipo)
                    if not chave or celulas[j] is None or celulas[j + 1] is None or (linha[j + 1] or '').strip('_.… \n'):
                        continue
                    achados.append(chave)
                    usadas.append(pymupdf.Rect(celulas[j]))
                    usadas.append(pymupdf.Rect(celulas[j + 1]))
                    x0, y0, x1, y1 = celulas[j + 1]
                    if valores.get(chave):
                        escritas.append((x0 + 3, (y0 + y1) / 2 + 3, valores[chave], 11, x1 - x0 - 6))

        tapar = []
        for base, chars in linhas:
            texto = ''.join(c[0] for c in chars)
            if not texto.strip():
                continue
            campos, novos = encontrar_campos(texto, tipo)
            desconhecidos.extend(novos)
            for inicio, fim, chave, marcador, etiqueta in campos:
                ponto = pymupdf.Point(chars[etiqueta][1] + 1, base - 2)
                if any(ponto in r for r in usadas):
                    continue
                achados.append(chave)
                valor = valores.get(chave)
                if marcador:
                    x, largura = chars[inicio][1], chars[fim - 1][2] - chars[inicio][1]
                    tapar.append(pymupdf.Rect(x, base - chars[inicio][3], chars[fim - 1][2], base + 2))
                    seguinte = next((c[1] for c in chars[fim:] if not c[0].isspace()), pagina.rect.width - 36)
                    escritas.append((x, base, valor or '__________', chars[inicio][3], max(seguinte - x - 2, largura)))
                elif valor and fim > inicio:
                    x = chars[inicio][1]
                    escritas.append((x + 2, base - 1.5, valor, chars[inicio][3], chars[fim - 1][2] - x - 4))
                elif valor:
                    x = chars[inicio - 1][2] + 3
                    seguinte = next((c[1] for c in chars[inicio:] if not c[0].isspace()), pagina.rect.width - 36)
                    escritas.append((x, base, valor, chars[inicio - 1][3], seguinte - x - 3))

        if tapar:
            for area in tapar:
                pagina.add_redact_annot(area, fill=(1, 1, 1))
            pagina.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        for x, base, valor, tamanho, largura in escritas:
            _escrever_pdf(pagina, x, base, valor, tamanho, largura)
        for tabela, textos, inicio, colunas in por_preencher:
            _preencher_tabela_pdf(pagina, tabela, textos, inicio, colunas, disciplinas)

    if not tem_texto and not tem_formulario:
        raise ValueError('Este PDF é uma imagem digitalizada: não tem texto que o sistema possa ler. '
                         'Importe o ficheiro Word original ou um PDF criado a partir dele.')
    if tem_formulario and hasattr(documento, 'bake'):
        documento.bake()
    return (documento.tobytes(garbage=3, deflate=True), list(dict.fromkeys(achados)),
            list(dict.fromkeys(desconhecidos))[:20], tem_tabela)


# ------------------------------------------------------------------ análise, geração e valores
def formato_do_ficheiro(dados):
    if dados.startswith(b'%PDF-'):
        return 'pdf'
    if dados.startswith(b'PK'):
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                if 'word/document.xml' in z.namelist():
                    return 'docx'
        except zipfile.BadZipFile:
            pass
    raise ValueError('Importe um ficheiro Word (.docx) ou PDF.')


_TITULOS = (
    ('MATRICULA', r'(boletim|ficha) de (matricula|inscricao)'),
    ('RECIBO', r'\brecibo\b'),
    ('CERTIFICADO', r'\bcertificado\b'),
    ('DECLARACAO', r'\bdeclaracao\b'),
    ('FICHA', r'ficha (do aluno|biografica|individual)'),
)


def detectar_tipo(dados):
    """De que documento é o ficheiro, pelo título (o primeiro que aparece no texto). None se não se perceber."""
    formato = formato_do_ficheiro(dados)
    try:
        if formato == 'docx':
            documento = _abrir_docx(dados)
            texto = '\n'.join(_texto_do_elemento(raiz) for raiz in _raizes(documento))
        else:
            import pymupdf
            with pymupdf.open(stream=dados, filetype='pdf') as documento:
                texto = documento[0].get_text()
    except ValueError:
        raise
    except Exception:
        raise ValueError('Não foi possível abrir o ficheiro.')
    norm = ' '.join(_normalizar(texto).split())
    achados = [(m.start(), tipo) for tipo, padrao in _TITULOS for m in [re.search(padrao, norm)] if m]
    return min(achados)[1] if achados else None


def analisar(dados, tipo):
    """Lê o modelo sem o alterar: que campos o sistema reconhece e o que ficaria por preencher."""
    if len(dados) > TAMANHO_MAXIMO:
        raise ValueError('O ficheiro ultrapassa 5 MB.')
    formato = formato_do_ficheiro(dados)
    preencher = preencher_docx if formato == 'docx' else preencher_pdf
    _, campos, desconhecidos, tem_tabela = preencher(dados, tipo, {}, None)
    if not campos and not tem_tabela:
        raise ValueError('Não foi reconhecido nenhum campo neste ficheiro. Use etiquetas seguidas de espaço em branco '
                         '(ex.: «Nome: ______», «Turma: ______») ou marcadores (ex.: {{nome_completo}}).')
    return formato, campos, desconhecidos, tem_tabela


def rotulos(tipo, chaves):
    nomes = {c: r for c, r, _ in campos_do_tipo(tipo)}
    return [{'campo': c, 'rotulo': nomes.get(c, c)} for c in chaves]


def gerar_de_modelo(dados, formato, tipo, valores, disciplinas=None, saida='pdf'):
    """Preenche o modelo e devolve os bytes em `saida` ('pdf' ou 'docx')."""
    if formato == 'pdf':
        if saida != 'pdf':
            raise ValueError('O modelo desta escola é um PDF: descarregue o documento em PDF.')
        return preencher_pdf(dados, tipo, valores, disciplinas)[0]
    preenchido = preencher_docx(dados, tipo, valores, disciplinas)[0]
    if saida == 'docx':
        return preenchido
    from apps.escudo.services import conversao
    return conversao.docx_para_pdf(preenchido)


def acrescentar_rodape_pdf(pdf, texto):
    """Linha de rodapé na última página (ex.: código de autenticidade do certificado)."""
    import pymupdf
    documento = pymupdf.open(stream=pdf, filetype='pdf')
    pagina = documento[-1]
    pagina.insert_text((36, pagina.rect.height - 18), texto, fontname='tiro', fontsize=8, color=(0.2, 0.2, 0.2))
    return documento.tobytes(garbage=3, deflate=True)


def juntar_pdfs(lista):
    import pymupdf
    destino = pymupdf.open()
    for pdf in lista:
        with pymupdf.open(stream=pdf, filetype='pdf') as origem:
            destino.insert_pdf(origem)
    return destino.tobytes(garbage=3, deflate=True)


def _data(valor):
    if not valor:
        return ''
    if isinstance(valor, datetime.datetime):
        valor = timezone.localtime(valor) if timezone.is_aware(valor) else valor
    if isinstance(valor, str):
        try:
            valor = datetime.date.fromisoformat(valor[:10])
        except ValueError:
            return valor
    return valor.strftime('%d/%m/%Y')


def _documentos_entregues(aluno):
    nomes = dict(aluno.DOCUMENTOS_PROCESSO)
    entregues = [nomes[c] for c in (aluno.documentos_processo or []) if c in nomes]
    return f"Sim: {', '.join(entregues)}" if entregues else 'Não'


def _idade(nascimento, hoje=None):
    """Idade em anos completos hoje; vazio sem data de nascimento ou com data futura."""
    if not nascimento:
        return ''
    if isinstance(nascimento, str):
        nascimento = datetime.date.fromisoformat(nascimento[:10])
    hoje = hoje or datetime.date.today()
    anos = hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))
    return '' if anos < 0 else f"{anos} {'ano' if anos == 1 else 'anos'}"


def valores_do_aluno(aluno, escola):
    from apps.alunos.inscricao import disciplinas_por_area, e_repetente, nomes_das_areas
    turma = getattr(aluno, 'turma', None)
    nome = (aluno.nome or '').strip()
    apelido = (aluno.apelido or '').strip()
    completo = nome if apelido.lower() in nome.lower() else f'{nome} {apelido}'.strip()
    numero = (aluno.numero_documento or getattr(aluno, 'bi_numero', '') or '').strip()
    turno = str(getattr(turma, 'turno', '') or '').strip()
    valores = {
        'nome_completo': completo, 'nome': nome, 'apelido': apelido, 'codigo_aluno': aluno.matricula,
        'data_nascimento': _data(aluno.data_nascimento),
        'idade': _idade(aluno.data_nascimento),
        'genero': {'M': 'Masculino', 'F': 'Feminino'}.get(str(aluno.genero or '').upper(), ''),
        'tipo_documento': aluno.tipo_documento if numero else '', 'numero_documento': numero, 'nuit': aluno.nuit,
        'pai': aluno.pai, 'mae': aluno.mae,
        'naturalidade': ', '.join(p for p in (aluno.distrito, aluno.provincia) if p),
        'distrito': aluno.distrito, 'provincia': aluno.provincia, 'morada': aluno.local_residencia,
        'encarregado': aluno.nome_responsavel, 'contacto_encarregado': aluno.contato_responsavel,
        'classe': aluno.classe or getattr(turma, 'grau_ano', ''), 'area': nomes_das_areas(disciplinas_por_area(aluno, escola)) or area_do_aluno(aluno),
        'turma': getattr(turma, 'nome', ''), 'turno': {'MANHA': 'Manhã'}.get(turno.upper(), turno.capitalize()),
        'sala': getattr(turma, 'sala', ''),
        'deficiencia': aluno.get_necessidade_especial_display() if aluno.necessidade_especial else 'Nenhuma',
        'nacionalidade': aluno.nacionalidade, 'orfandade': aluno.get_orfandade_display() if aluno.orfandade else '',
        'repetente': 'Sim' if e_repetente(aluno) else 'Não',
        'ultima_escola': aluno.ultima_escola, 'ultima_escola_ano': aluno.ultima_escola_ano,
        'documentos_processo': _documentos_entregues(aluno),
        # «Eu próprio»: o aluno não tem parentesco consigo, o campo sai trancado
        'parentesco': '----' if aluno.encarregado_parentesco == 'PROPRIO'
        else (aluno.get_encarregado_parentesco_display() if aluno.encarregado_parentesco else ''),
        'profissao_encarregado': aluno.encarregado_profissao,
        'ano_lectivo': getattr(turma, 'ano_letivo', '') or getattr(escola, 'ano_letivo_ativo', ''),
        'escola': getattr(escola, 'nome', ''), 'data_matricula': _data(aluno.created_at),
        'data_emissao': _data(timezone.localdate()),
    }
    return {k: str(v).strip() for k, v in valores.items() if v}


def valores_do_recibo(pagamento, escola):
    """Só para pagamentos LIQUIDADOS: um modelo de recibo importado nunca é usado numa cobrança por pagar."""
    from apps.pagamentos.numeracao import garantir_recibo
    valor = pagamento.valor_pago or pagamento.valor
    valores = valores_do_aluno(pagamento.aluno, escola) if pagamento.aluno else {}
    extra = {
        'numero_recibo': garantir_recibo(pagamento),
        'valor': f'{valor:.2f}'.replace('.', ',') + ' MZN',
        'valor_extenso': numero_para_extenso_meticais(valor),
        'mes_referencia': pagamento.mes_referencia, 'descricao': pagamento.descricao,
        'metodo_pagamento': pagamento.metodo_pagamento, 'data_pagamento': _data(pagamento.data_pagamento),
        'estado': 'PAGO',
    }
    valores.update({k: str(v).strip() for k, v in extra.items() if v})
    return valores


def modelo_base_docx(tipo):
    """Modelo de partida em Word, com marcadores, que a escola ajusta ao seu gosto e volta a importar."""
    import docx
    from docx.shared import Pt
    documento = docx.Document()
    estilo = documento.styles['Normal']
    estilo.font.name = 'Times New Roman'
    estilo.font.size = Pt(12)
    for texto in ('REPÚBLICA DE MOÇAMBIQUE', 'MINISTÉRIO DA EDUCAÇÃO E CULTURA', '{{escola}}', TIPOS[tipo].upper()):
        p = documento.add_paragraph()
        p.alignment = 1
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(texto)
        run.bold = True
        if texto == '{{escola}}':
            run.font.size = Pt(14)   # nome da escola em destaque
    extras = {'RECIBO': _CAMPOS_RECIBO, 'DECLARACAO': _CAMPOS_NOTAS, 'CERTIFICADO': _CAMPOS_NOTAS}.get(tipo, ())
    chaves = ['nome_completo', 'codigo_aluno', 'data_nascimento', 'genero', 'numero_documento', 'pai', 'mae',
              'naturalidade', 'encarregado', 'contacto_encarregado', 'classe', 'area', 'turma', 'turno', 'ano_lectivo']
    if tipo == 'RECIBO':
        chaves = ['nome_completo', 'codigo_aluno', 'classe', 'turma', 'encarregado']
    if tipo == 'MATRICULA':
        for posicao, chave in enumerate(('nacionalidade', 'deficiencia', 'orfandade'), 1):
            chaves.insert(chaves.index('naturalidade') + posicao, chave)
        chaves.insert(chaves.index('encarregado') + 1, 'parentesco')
        chaves.insert(chaves.index('parentesco') + 1, 'profissao_encarregado')
        chaves.insert(chaves.index('classe'), 'repetente')
        chaves += ['ultima_escola', 'ultima_escola_ano', 'documentos_processo']
    chaves += [c for c, _, _ in extras]
    nomes = {c: r for c, r, _ in campos_do_tipo(tipo)}
    tabela = documento.add_table(rows=0, cols=2)
    tabela.style = 'Table Grid'
    for chave in chaves:
        celulas = tabela.add_row().cells
        celulas[0].text = nomes[chave].replace(' (só por marcador)', '')
        celulas[1].text = '{{' + chave + '}}'
    if tipo in TIPOS_COM_DISCIPLINAS:
        documento.add_paragraph()
        cabecalho = (['N.º', 'Disciplina', '1º Trim.', '2º Trim.', '3º Trim.', 'Média', 'Por extenso']
                     if tipo in ('DECLARACAO', 'CERTIFICADO') else ['N.º', 'Código', 'Disciplina', 'Carga Horária'])
        t = documento.add_table(rows=2, cols=len(cabecalho))
        t.style = 'Table Grid'
        for celula, texto in zip(t.rows[0].cells, cabecalho):
            celula.text = texto
    documento.add_paragraph()
    documento.add_paragraph('Data de emissão: {{data_emissao}}')
    secretaria = 'O Chefe da Secretaria' if tipo == 'MATRICULA' else 'A Secretaria Escolar'
    documento.add_paragraph(f'{secretaria}: ________________      O Director: ________________')
    saida = io.BytesIO()
    documento.save(saida)
    return saida.getvalue()
