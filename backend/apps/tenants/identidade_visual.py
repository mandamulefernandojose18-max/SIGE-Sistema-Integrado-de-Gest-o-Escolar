"""Identidade visual por instituição: várias imagens e, para cada tipo de documento, qual sai no cabeçalho
e qual sai como marca de água.

A definição «geral» continua nos campos da escola (logo_*, marca_dagua_*); `Escola.identidade_visual` guarda
as imagens importadas e apenas as excepções por documento. Tudo é lido da escola do próprio documento:
nenhuma instituição vê ou usa imagens de outra.
"""
import base64
import contextvars
import functools
import hashlib
import inspect
import io
import logging

EMBLEMA = 'emblema'
NENHUM = 'nenhum'
SISTEMA = 'sistema'           # «documento» à parte: o fundo dos ecrãs da própria aplicação
PREDEFINIDO = 'predefinido'   # sem escolha aqui: vale o cartão «Fundo do Sistema»
PAPEIS = ('cabecalho', 'marca_dagua')
MAX_IMAGENS = 12
TAMANHO_MAX = 2 * 1024 * 1024
LADO_MIN, LADO_MAX = 64, 4000
LADO_GUARDADO = 800  # chega para impressão e mantém leve cada consulta da escola

# (chave, rótulo, aceita marca de água)
DOCUMENTOS = (
    ('pauta', 'Pautas (frequência e exames)', True),
    ('acta', 'Actas do conselho', True),
    ('caderneta', 'Cadernetas', True),
    ('boletim', 'Boletins', True),
    ('declaracao', 'Declarações', True),
    ('certificado', 'Certificados', True),
    ('termo_exame', 'Termos de exame', True),
    ('ficha', 'Fichas de aluno', True),
    ('recibo', 'Recibos', True),
    ('guia', 'Guias (transferência e marcha)', True),
    ('lista', 'Listas (turmas, funcionários, avaliações)', True),
    ('estatistica', 'Mapas estatísticos', True),
    # A folha é lida por leitura óptica: uma imagem por baixo das bolhas prejudicaria a correcção.
    ('folha_resposta', 'Folhas de resposta', False),
)
CHAVES = tuple(d[0] for d in DOCUMENTOS)
COM_MARCA = tuple(d[0] for d in DOCUMENTOS if d[2])
# Geradores que já desenham a marca de água geral; nos restantes só sai quando a escola a pede.
MARCA_NATIVA = ('acta', 'caderneta', 'boletim', 'declaracao', 'certificado', 'recibo')
# Moldura «Losangos» da página: os mesmos geradores desenham-na sozinhos (têm margem de 1 cm); nos restantes só sai
# quando a escola a escolhe, sobreposta ao PDF já pronto. A folha de resposta nunca a leva (leitura óptica).
# O recibo sai sem moldura; a escola ainda a pode marcar em Definições.
SEM_MOLDURA_POR_OMISSAO = ('recibo',)
MOLDURA_NATIVA = tuple(c for c in MARCA_NATIVA if c not in SEM_MOLDURA_POR_OMISSAO)
SEM_MOLDURA = ('folha_resposta',)
COM_MOLDURA = tuple(c for c in CHAVES if c not in SEM_MOLDURA)

# Cor da barra de título (fundo escuro com texto branco): cada documento tem a sua; sem escolha da escola mantém a de origem.
COR_TITULO_PADRAO = '#1E3A8A'
COR_TITULO_PADRAO_DOC = {'folha_resposta': '#0A1F40'}
CONTRASTE_MIN = 4.5   # com o texto branco (WCAG AA): barras claras deixariam o título ilegível


class IdentidadeInvalida(ValueError):
    pass


# ---------------------------------------------------------------- contexto do documento em geração
_contexto = contextvars.ContextVar('sige_documento', default=None)


def _escola_dos_argumentos(args):
    escola = args.get('escola')
    if escola is None and isinstance(args.get('caderneta_data'), dict):
        escola = args['caderneta_data'].get('escola')
    if escola is None and isinstance(args.get('cab'), dict):
        escola = args['cab'].get('escola')
    if escola is None:
        escola = getattr(args.get('t'), 'escola', None)
    return escola


def documento(tipo, por_argumento=None):
    """Marca um gerador com o tipo de documento (ou lê-o do argumento `por_argumento`, nos lotes)."""
    def decorar(funcao):
        assinatura = inspect.signature(funcao)

        @functools.wraps(funcao)
        def envolvida(*a, **k):
            args = assinatura.bind_partial(*a, **k).arguments
            chave = tipo
            if por_argumento:
                chave = str(args.get(por_argumento) or '').strip().lower()
                chave = chave if chave in CHAVES else tipo
            anterior = _contexto.get()
            escola = _escola_dos_argumentos(args)
            ctx = {'tipo': chave, 'marca_desenhada': False, 'moldura_desenhada': False, 'pai': anterior, 'escola': escola}
            ficha = _contexto.set(ctx)
            try:
                resultado = funcao(*a, **k)
                if anterior is None:
                    if not ctx['marca_desenhada']:
                        resultado = _aplicar_marca(resultado, escola, chave)
                    resultado = _aplicar_moldura(resultado, escola, chave, ctx)
                return resultado
            finally:
                _contexto.reset(ficha)
        return envolvida
    return decorar


def tipo_actual():
    ctx = _contexto.get()
    return ctx['tipo'] if ctx else None


def marca_tratada():
    ctx = _contexto.get()
    if ctx:
        ctx['marca_desenhada'] = True


def moldura_tratada():
    """O gerador já desenhou a moldura: avisa este documento e os que o contêm, para não a repetir."""
    ctx = _contexto.get()
    while ctx:
        ctx['moldura_desenhada'] = True
        ctx = ctx.get('pai')


# ---------------------------------------------------------------- leitura
def dados_de(escola):
    """`identidade_visual` da escola (aceita o objecto ou o dicionário usado em alguns geradores)."""
    if isinstance(escola, dict):
        obj = escola.get('obj')
        if obj is not None:
            return dados_de(obj)
        valor = escola.get('identidade_visual')
        if valor is None and escola.get('id'):
            from django.core.exceptions import ValidationError
            from .models import Escola
            try:
                valor = Escola.todas.filter(id=escola['id']).values_list('identidade_visual', flat=True).first()
            except (ValueError, ValidationError):
                valor = None
    else:
        valor = getattr(escola, 'identidade_visual', None)
    return valor if isinstance(valor, dict) else {}


def _imagem(dados, id_imagem):
    return next((i.get('dados') for i in dados.get('imagens') or [] if i.get('id') == id_imagem), None)


def escolha(escola, papel, tipo=None):
    """Excepção definida para este documento: ('imagem', dados) | ('emblema', None) | ('nenhum', None) | None."""
    tipo = tipo or tipo_actual()
    if not escola or not tipo:
        return None
    dados = dados_de(escola)
    id_imagem = (dados.get(papel) or {}).get(tipo)
    if not id_imagem:
        return None
    if id_imagem in (EMBLEMA, NENHUM):
        return id_imagem, None
    ref = _imagem(dados, id_imagem)
    return ('imagem', ref) if ref else None


def moldura_escolha(escola, tipo=None):
    """Escolha da escola para a moldura deste documento: True (leva), False (não leva) ou None (sem escolha)."""
    tipo = tipo or tipo_actual()
    if not escola or not tipo:
        return None
    ctx = _contexto.get()
    if ctx is not None and tipo in ctx.setdefault('moldura', {}):
        return ctx['moldura'][tipo]       # uma só leitura por documento gerado (nao por pagina)
    valor = (dados_de(escola).get('moldura') or {}).get(tipo)
    valor = valor if isinstance(valor, bool) else None
    if ctx is not None:
        ctx['moldura'][tipo] = valor
    return valor


def cor_padrao(tipo):
    return COR_TITULO_PADRAO_DOC.get(tipo, COR_TITULO_PADRAO)


def _luminancia(hexa):
    def linear(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contraste_com_branco(hexa):
    return 1.05 / (_luminancia(hexa) + 0.05)


def _hex_valido(valor):
    return isinstance(valor, str) and len(valor) == 7 and valor[0] == '#' and \
        all(ch in '0123456789abcdefABCDEF' for ch in valor[1:])


def _cor_utilizavel(valor):
    return _hex_valido(valor) and contraste_com_branco(valor) >= CONTRASTE_MIN


def cor_titulo(padrao):
    """Cor da barra de título do documento em geração: a que a escola escolheu para ele ou, sem escolha, `padrao`.

    `padrao` pode ser um texto «#RRGGBB» (devolve texto) ou uma cor do ReportLab (devolve cor do ReportLab).
    """
    ctx = _contexto.get()
    if not ctx:
        return padrao
    tipo = ctx['tipo']
    if tipo not in ctx.setdefault('cor_titulo', {}):          # uma só leitura por documento gerado
        escola, pai = ctx.get('escola'), ctx.get('pai')
        while not escola and pai:
            escola, pai = pai.get('escola'), pai.get('pai')
        valor = (dados_de(escola).get('cor_titulo') or {}).get(tipo) if escola else None
        ctx['cor_titulo'][tipo] = valor.upper() if _cor_utilizavel(valor) else None
    escolhida = ctx['cor_titulo'][tipo]
    if not escolhida:
        return padrao
    if isinstance(padrao, str):
        return escolhida
    from reportlab.lib import colors
    return colors.HexColor(escolhida)


def _aplicar_moldura(resultado, escola, tipo, ctx):
    """Põe a moldura nos PDF que a escola escolheu e cujos geradores não a desenham sozinhos."""
    if ctx.get('moldura_desenhada') or tipo not in COM_MOLDURA or not escola:
        return resultado
    if moldura_escolha(escola, tipo) is not True:
        return resultado
    conteudo = resultado.getvalue() if isinstance(resultado, io.BytesIO) else resultado
    if not isinstance(conteudo, bytes) or not conteudo.startswith(b'%PDF'):
        return resultado
    try:
        final = sobrepor_moldura(conteudo)
    except Exception:
        # Um PDF sem moldura é melhor do que nenhum PDF.
        logging.getLogger(__name__).exception('Não foi possível pôr a moldura no documento «%s».', tipo)
        return resultado
    return io.BytesIO(final) if isinstance(resultado, io.BytesIO) else final


def _aplicar_marca(resultado, escola, tipo):
    """Põe a marca de água nos PDF cujos geradores não a desenham, só quando a escola a pediu para eles."""
    if tipo not in COM_MARCA or not escola:
        return resultado
    conteudo = resultado.getvalue() if isinstance(resultado, io.BytesIO) else resultado
    if not isinstance(conteudo, bytes) or not conteudo.startswith(b'%PDF'):
        return resultado
    if escolha(escola, 'marca_dagua', tipo) is None and not dados_de(escola).get('marca_em_todos'):
        return resultado
    from apps.documentos.services.pdf_service import resolver_marca_dagua_escola
    imagem = resolver_marca_dagua_escola(escola)
    if not imagem:
        return resultado
    final = sobrepor_marca(conteudo, imagem)
    return io.BytesIO(final) if isinstance(resultado, io.BytesIO) else final


def sobrepor_marca(pdf, imagem):
    from pypdf import PdfReader, PdfWriter
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas

    escritor = PdfWriter()
    escritor.append(PdfReader(io.BytesIO(pdf)))
    folhas = {}
    for pagina in escritor.pages:
        tamanho = (float(pagina.mediabox.width), float(pagina.mediabox.height))
        if tamanho not in folhas:
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=tamanho)
            c.setFillAlpha(0.08)
            lado = 9.5 * cm
            c.drawImage(imagem, (tamanho[0] - lado) / 2, (tamanho[1] - lado) / 2, width=lado, height=lado,
                        mask='auto', preserveAspectRatio=True)
            c.save()
            folhas[tamanho] = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
        pagina.merge_page(folhas[tamanho])
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue()


def _caixa_do_conteudo(pagina):
    """(x0, y0, x1, y1) ocupado pelo que está desenhado na página, com a origem em baixo à esquerda; None se vazia."""
    largura, altura = pagina.rect.width, pagina.rect.height
    x0 = y0 = float('inf')
    x1 = y1 = float('-inf')
    for tipo, caixa in pagina.get_bboxlog():
        if tipo.startswith(('clip', 'ignore')):
            continue
        a, b, c, d = caixa
        if c <= a or d <= b or ((c - a) > 0.99 * largura and (d - b) > 0.99 * altura):
            continue                      # vazio ou fundo da página inteira (a folha toda, de bordo a bordo)
        x0, y0, x1, y1 = min(x0, a), min(y0, b), max(x1, c), max(y1, d)
    if x0 == float('inf'):
        return None
    return x0, altura - y1, x1, altura - y0


def sobrepor_moldura(pdf):
    """Põe a moldura «Losangos» em todas as páginas de um PDF já pronto.

    O que estiver desenhado dentro da zona da moldura (documentos com margens estreitas, como as pautas)
    é reduzido, só nessa página e só o necessário, para ficar inteiro e sem tocar nas linhas.
    """
    try:
        import pymupdf as fitz
    except ImportError:  # versões antigas do PyMuPDF
        import fitz
    from pypdf import PdfReader, PdfWriter, Transformation
    from reportlab.pdfgen import canvas
    from apps.documentos.services.pdf_service import MOLDURA_RESERVA, desenhar_moldura_losangos

    medidas = fitz.open(stream=pdf, filetype='pdf')
    escritor = PdfWriter()
    escritor.append(PdfReader(io.BytesIO(pdf)))
    folhas = {}
    for numero, pagina in enumerate(escritor.pages):
        largura, altura = float(pagina.mediabox.width), float(pagina.mediabox.height)
        caixa = _caixa_do_conteudo(medidas[numero]) if not medidas[numero].rotation else None
        if caixa:
            x0, y0, x1, y1 = caixa
            livre = (largura - 2 * MOLDURA_RESERVA, altura - 2 * MOLDURA_RESERVA)
            ocupado = (x1 - x0, y1 - y0)
            fora = x0 < MOLDURA_RESERVA - 0.5 or y0 < MOLDURA_RESERVA - 0.5 or \
                x1 > largura - MOLDURA_RESERVA + 0.5 or y1 > altura - MOLDURA_RESERVA + 0.5
            if fora and ocupado[0] > 0 and ocupado[1] > 0:
                escala = min(1.0, livre[0] / ocupado[0], livre[1] / ocupado[1])
                dx = largura / 2 - escala * (x0 + x1) / 2
                dy = altura / 2 - escala * (y0 + y1) / 2
                pagina.add_transformation(Transformation().scale(escala, escala).translate(dx, dy))
        tamanho = (largura, altura)
        if tamanho not in folhas:
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=tamanho)
            desenhar_moldura_losangos(c, largura, altura)
            c.save()
            folhas[tamanho] = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
        pagina.merge_page(folhas[tamanho])
    medidas.close()
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue()


# ---------------------------------------------------------------- gestão (só a própria escola)
def id_de(ref):
    return 'img_' + hashlib.sha1(ref.encode('utf-8')).hexdigest()[:12]


def _referencia_valida(ref):
    return isinstance(ref, str) and ref.startswith(('data:image/', 'http://', 'https://'))


def carregar(escola):
    """Estado completo para gerir: inclui (uma vez) as imagens que a escola já tinha nos campos antigos."""
    guardado = escola.identidade_visual if isinstance(escola.identidade_visual, dict) else {}
    imagens = [dict(i) for i in guardado.get('imagens') or []]
    antigas = [(escola.logo_base64 or escola.logo_url, 'Logótipo da escola'),
               (escola.marca_dagua_base64 or escola.marca_dagua_url, 'Marca de água')]
    if not guardado.get('importado'):
        galeria = escola.galeria_logos if isinstance(escola.galeria_logos, list) else []
        antigas += [(g.get('url'), g.get('nome')) for g in galeria if isinstance(g, dict)]
    for ref, nome in antigas:
        if _referencia_valida(ref) and not any(i['dados'] == ref for i in imagens):
            imagens.append({'id': id_de(ref), 'nome': (nome or 'Imagem')[:80], 'dados': ref})
    sistema = guardado.get('marca_sistema')
    if sistema not in (EMBLEMA, NENHUM) and not any(i['id'] == sistema for i in imagens):
        sistema = None
    return {
        'importado': True,
        'imagens': imagens,
        'cabecalho': dict(guardado.get('cabecalho') or {}),
        'marca_dagua': dict(guardado.get('marca_dagua') or {}),
        'marca_em_todos': bool(guardado.get('marca_em_todos')),
        # Marca de água do próprio sistema (fundo dos ecrãs): None = o fundo definido no cartão «Fundo do Sistema»
        'marca_sistema': sistema,
        'moldura': {d: v for d, v in (guardado.get('moldura') or {}).items() if d in COM_MOLDURA and isinstance(v, bool)},
        'cor_titulo': {d: v.upper() for d, v in (guardado.get('cor_titulo') or {}).items()
                       if d in CHAVES and _cor_utilizavel(v)},
    }


def padrao(escola, estado):
    """Definição geral em vigor, lida dos campos da escola."""
    def procurar(ref):
        return next((i['id'] for i in estado['imagens'] if i['dados'] == ref), EMBLEMA)

    logo = escola.logo_base64 or escola.logo_url
    marca = escola.marca_dagua_base64 or escola.marca_dagua_url
    modo_logo = escola.modo_uso_logo or 'DOCUMENTOS'
    modo_md = escola.marca_dagua_modo or 'EMBLEMA_NACIONAL'
    cabecalho = EMBLEMA
    if not escola.usar_emblema_nacional and logo and modo_logo != 'APENAS_MARCA_DAGUA':
        cabecalho = procurar(logo)
    if modo_md == 'NENHUM':
        agua = NENHUM
    elif marca and (modo_md == 'ESPECIFICA' or modo_logo == 'APENAS_MARCA_DAGUA'):
        agua = procurar(marca)
    elif logo and (modo_md == 'MESMO_LOGO' or modo_logo == 'DOCUMENTOS_E_MARCA_DAGUA'):
        agua = procurar(logo)
    else:
        agua = EMBLEMA
    return {'cabecalho': cabecalho, 'marca_dagua': agua}


def _gravar(escola, estado, geral):
    def campos(id_imagem):
        ref = _imagem(estado, id_imagem)
        if not ref:
            return None, None
        return (ref, None) if ref.startswith('data:') else (None, ref)

    escola.logo_base64, escola.logo_url = campos(geral['cabecalho'])
    escola.usar_emblema_nacional = not (escola.logo_base64 or escola.logo_url)
    escola.marca_dagua_base64, escola.marca_dagua_url = campos(geral['marca_dagua'])
    if geral['marca_dagua'] == NENHUM:
        escola.marca_dagua_modo = 'NENHUM'
    else:
        escola.marca_dagua_modo = 'ESPECIFICA' if (escola.marca_dagua_base64 or escola.marca_dagua_url) else 'EMBLEMA_NACIONAL'
    escola.modo_uso_logo = 'DOCUMENTOS'
    escola.identidade_visual = estado
    escola.save(update_fields=['logo_base64', 'logo_url', 'usar_emblema_nacional', 'marca_dagua_base64',
                               'marca_dagua_url', 'marca_dagua_modo', 'modo_uso_logo', 'identidade_visual',
                               'updated_at'])


def preparar_imagem(dados):
    """Valida o ficheiro e devolve-o em PNG (orientação corrigida, lado máximo LADO_GUARDADO)."""
    from PIL import Image, ImageOps
    if not isinstance(dados, str) or not dados.startswith('data:image/') or ',' not in dados:
        raise IdentidadeInvalida('Escolha um ficheiro de imagem PNG, JPG ou WebP.')
    try:
        bruto = base64.b64decode(dados.split(',', 1)[1], validate=False)
        if len(bruto) > TAMANHO_MAX:
            raise IdentidadeInvalida('A imagem excede 2 MB.')
        imagem = Image.open(io.BytesIO(bruto))
        formato, (largura, altura) = (imagem.format or '').upper(), imagem.size
        if formato not in ('PNG', 'JPEG', 'WEBP'):
            raise IdentidadeInvalida('A imagem tem de ser PNG, JPG ou WebP.')
        if min(largura, altura) < LADO_MIN:
            raise IdentidadeInvalida(f'Imagem demasiado pequena para impressão (mínimo {LADO_MIN} píxeis).')
        if max(largura, altura) > LADO_MAX:
            raise IdentidadeInvalida(f'Imagem demasiado grande (máximo {LADO_MAX} píxeis de lado).')
        imagem = ImageOps.exif_transpose(imagem).convert('RGBA')
        imagem.thumbnail((LADO_GUARDADO, LADO_GUARDADO))
        saida = io.BytesIO()
        imagem.save(saida, 'PNG', optimize=True)
    except IdentidadeInvalida:
        raise
    except Exception:
        raise IdentidadeInvalida('O ficheiro não é uma imagem válida.')
    return 'data:image/png;base64,' + base64.b64encode(saida.getvalue()).decode()


def adicionar(escola, nome, dados):
    dados = preparar_imagem(dados)
    estado = carregar(escola)
    geral = padrao(escola, estado)
    existente = next((i for i in estado['imagens'] if i['dados'] == dados), None)
    if existente:
        return existente['id']
    if len(estado['imagens']) >= MAX_IMAGENS:
        raise IdentidadeInvalida(f'Limite de {MAX_IMAGENS} imagens. Elimine uma para importar outra.')
    novo = {'id': id_de(dados), 'nome': (str(nome or '').strip() or f"Imagem {len(estado['imagens']) + 1}")[:80],
            'dados': dados}
    estado['imagens'].append(novo)
    _gravar(escola, estado, geral)
    return novo['id']


def definir_uso(escola, id_imagem, papel, valor):
    """`valor`: 'todos', lista de documentos (só esses) ou None (deixa de ter este uso)."""
    estado = carregar(escola)
    geral = padrao(escola, estado)
    if papel not in PAPEIS:
        raise IdentidadeInvalida('Uso desconhecido.')
    if id_imagem == NENHUM:
        if papel != 'marca_dagua':
            raise IdentidadeInvalida('O cabeçalho dos documentos tem sempre um logótipo ou o Emblema Nacional.')
    elif id_imagem != EMBLEMA and not _imagem(estado, id_imagem):
        raise IdentidadeInvalida('Imagem não encontrada nesta instituição.')

    permitidos = CHAVES if papel == 'cabecalho' else COM_MARCA
    excepcoes = {d: i for d, i in estado[papel].items() if i != id_imagem}
    if valor == 'todos':
        excepcoes = {}
        geral[papel] = id_imagem
        if papel == 'marca_dagua':
            estado['marca_em_todos'] = id_imagem != NENHUM
    else:
        if valor is not None:
            if not isinstance(valor, list) or any(d not in permitidos for d in valor):
                raise IdentidadeInvalida('Lista de documentos inválida.')
            excepcoes.update({d: id_imagem for d in valor})
        if geral[papel] == id_imagem and id_imagem != EMBLEMA:
            geral[papel] = EMBLEMA
            if papel == 'marca_dagua':
                estado['marca_em_todos'] = False
    estado[papel] = excepcoes
    _gravar(escola, estado, geral)


def definir_documento(escola, tipo, papel, id_imagem):
    """Muda só o que sai num documento; os restantes mantêm-se."""
    estado = carregar(escola)
    geral = padrao(escola, estado)
    if tipo == SISTEMA and papel == 'marca_dagua':
        return definir_sistema(escola, id_imagem)
    if papel not in PAPEIS or tipo not in (CHAVES if papel == 'cabecalho' else COM_MARCA):
        raise IdentidadeInvalida('Documento ou uso desconhecido.')
    if id_imagem == NENHUM and papel != 'marca_dagua':
        raise IdentidadeInvalida('O cabeçalho dos documentos tem sempre um logótipo ou o Emblema Nacional.')
    if id_imagem not in (EMBLEMA, NENHUM) and not _imagem(estado, id_imagem):
        raise IdentidadeInvalida('Imagem não encontrada nesta instituição.')
    estado[papel][tipo] = id_imagem
    # Igual à definição geral: não é preciso guardar excepção (excepto marca de água onde ela não sai sozinha).
    if id_imagem == geral[papel] and (papel == 'cabecalho' or tipo in MARCA_NATIVA or estado['marca_em_todos']):
        del estado[papel][tipo]
    _gravar(escola, estado, geral)


def _ligar_fundo_do_sistema(escola):
    """Quem escolhe uma marca de água para o sistema quer vê-la: se o fundo estava desligado, volta a «marca de água»."""
    if escola.imagem_fundo_modo == 'nenhum':
        escola.imagem_fundo_modo = 'marca_dagua'
        escola.save(update_fields=['imagem_fundo_modo', 'updated_at'])


def definir_sistema(escola, id_imagem, activo=True):
    """Imagem que serve de marca de água do sistema (fundo dos ecrãs desta instituição). Só há uma de cada vez.

    `id_imagem`: id de uma imagem da escola, 'emblema', 'nenhum' ou 'predefinido' (volta ao cartão «Fundo do Sistema»).
    `activo=False` retira-a, só se for essa a que está em uso.
    """
    estado = carregar(escola)
    geral = padrao(escola, estado)
    if id_imagem == PREDEFINIDO:
        estado['marca_sistema'] = None
    elif id_imagem not in (EMBLEMA, NENHUM) and not _imagem(estado, id_imagem):
        raise IdentidadeInvalida('Imagem não encontrada nesta instituição.')
    elif activo:
        estado['marca_sistema'] = id_imagem
        if id_imagem != NENHUM:
            _ligar_fundo_do_sistema(escola)
    elif estado['marca_sistema'] == id_imagem:
        estado['marca_sistema'] = None
    _gravar(escola, estado, geral)


def marca_sistema_de(escola):
    """O que o ecrã mostra como marca de água do sistema: None (fundo predefinido), 'nenhum' ou a imagem."""
    estado = carregar(escola)
    escolhida = estado['marca_sistema']
    if escolhida in (None, NENHUM):
        return escolhida
    return 'img/emblema-mocambique.png' if escolhida == EMBLEMA else _imagem(estado, escolhida)


def definir_molduras(escola, escolhas):
    """`escolhas`: {documento: True|False}. Só guarda o que difere do que o documento faz sozinho."""
    if not isinstance(escolhas, dict) or not escolhas:
        raise IdentidadeInvalida('Indique os documentos.')
    estado = carregar(escola)
    geral = padrao(escola, estado)
    for tipo, leva in escolhas.items():
        if tipo not in COM_MOLDURA:
            raise IdentidadeInvalida('Este documento não tem moldura ou é desconhecido.')
        if not isinstance(leva, bool):
            raise IdentidadeInvalida('Indique Sim ou Não para cada documento.')
        if leva == (tipo in MOLDURA_NATIVA):
            estado['moldura'].pop(tipo, None)
        else:
            estado['moldura'][tipo] = leva
    _gravar(escola, estado, geral)


def definir_cores_titulo(escola, escolhas):
    """`escolhas`: {documento: '#RRGGBB' | None}. None volta à cor de origem do documento."""
    if not isinstance(escolhas, dict) or not escolhas:
        raise IdentidadeInvalida('Indique os documentos.')
    estado = carregar(escola)
    geral = padrao(escola, estado)
    for tipo, cor in escolhas.items():
        if tipo not in CHAVES:
            raise IdentidadeInvalida('Documento desconhecido.')
        if cor is None:
            estado['cor_titulo'].pop(tipo, None)
            continue
        if not _hex_valido(cor):
            raise IdentidadeInvalida('Cor inválida. Escolha uma cor no seletor.')
        if contraste_com_branco(cor) < CONTRASTE_MIN:
            raise IdentidadeInvalida('Cor demasiado clara: o título, a branco, não se leria. Escolha uma cor mais escura.')
        if cor.upper() == cor_padrao(tipo):
            estado['cor_titulo'].pop(tipo, None)
        else:
            estado['cor_titulo'][tipo] = cor.upper()
    _gravar(escola, estado, geral)


def efectivo(escola, estado):
    """O que cada documento recebe de facto."""
    geral = padrao(escola, estado)
    cabecalho = {d: estado['cabecalho'].get(d, geral['cabecalho']) for d in CHAVES}
    marca = {}
    for d in COM_MARCA:
        sai_sozinha = d in MARCA_NATIVA or estado['marca_em_todos']
        marca[d] = estado['marca_dagua'].get(d, geral['marca_dagua'] if sai_sozinha else NENHUM)
    moldura = {d: estado['moldura'].get(d, d in MOLDURA_NATIVA) for d in COM_MOLDURA}
    cores = {d: estado['cor_titulo'].get(d, cor_padrao(d)) for d in CHAVES}
    return {'cabecalho': cabecalho, 'marca_dagua': marca, 'moldura': moldura, 'cor_titulo': cores,
            'sistema': estado['marca_sistema'] or PREDEFINIDO}


def renomear(escola, id_imagem, nome):
    estado = carregar(escola)
    geral = padrao(escola, estado)
    alvo = next((i for i in estado['imagens'] if i['id'] == id_imagem), None)
    if not alvo or not str(nome or '').strip():
        raise IdentidadeInvalida('Indique um nome para uma imagem desta instituição.')
    alvo['nome'] = str(nome).strip()[:80]
    _gravar(escola, estado, geral)


def eliminar(escola, id_imagem):
    estado = carregar(escola)
    geral = padrao(escola, estado)
    ref = _imagem(estado, id_imagem)
    if not ref:
        raise IdentidadeInvalida('Imagem não encontrada nesta instituição.')
    estado['imagens'] = [i for i in estado['imagens'] if i['id'] != id_imagem]
    if estado['marca_sistema'] == id_imagem:
        estado['marca_sistema'] = EMBLEMA
    for papel in PAPEIS:
        estado[papel] = {d: i for d, i in estado[papel].items() if i != id_imagem}
        if geral[papel] == id_imagem:
            geral[papel] = EMBLEMA
            if papel == 'marca_dagua':
                estado['marca_em_todos'] = False
    if isinstance(escola.galeria_logos, list):
        escola.galeria_logos = [g for g in escola.galeria_logos if not (isinstance(g, dict) and g.get('url') == ref)]
        escola.save(update_fields=['galeria_logos'])
    _gravar(escola, estado, geral)


def resumo(escola):
    estado = carregar(escola)
    return {
        'documentos': [{'chave': c, 'rotulo': r, 'marca_dagua': m, 'moldura': c in COM_MOLDURA, 'cor_padrao': cor_padrao(c)}
                       for c, r, m in DOCUMENTOS],
        'imagens': estado['imagens'],
        'geral': padrao(escola, estado),
        'efectivo': efectivo(escola, estado),
        'max_imagens': MAX_IMAGENS,
    }
