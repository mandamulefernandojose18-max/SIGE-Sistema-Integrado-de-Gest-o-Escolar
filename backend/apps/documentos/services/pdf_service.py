"""
Serviço de Geração de PDFs Oficiais com ReportLab — SIGEIMA
Gera PDFs com fidelidade absoluta às normas oficiais do MEC (Moçambique)
e ao layout padrão oficial (Certificados, Declarações, Boletins e Pautas).
Tipografia estritamente em Times-Roman, Times-Bold e Times-Italic,
molduras oficiais da página (dupla para certificados, simples para declarações/boletins),
marca d'água semi-transparente do Emblema da República de Moçambique,
pontilhado de preenchimento milimétrico e suporte dinâmico a Portrait/Landscape.
"""
from .area_aluno import sufixo_area
from .modelos_documento import _data
from .regras_medias import limite_positiva
from .assinantes import assinantes_da_escola
from common.utils.avaliacoes_mocambique import obter_disciplinas_plano_curricular
import io
import os
import datetime
import re
import unicodedata
import base64
import qrcode
from PIL import Image
from apps.tenants import identidade_visual
from apps.tenants.identidade_visual import documento


def _codigo_cert_registado(escola, aluno):
    """Código de autenticidade aleatório e registado (a verificação pública só aceita códigos registados)."""
    from apps.certificados.services import codigo_certificado_conclusao
    return codigo_certificado_conclusao(escola or aluno.escola, aluno)


from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    SimpleDocTemplate as _ReportLabSimpleDocTemplate, Paragraph as _ReportLabParagraph,
    Spacer, Table, TableStyle as _ReportLabTableStyle, Image as RLImage, KeepTogether, PageBreak, Flowable,
    CondPageBreak, KeepInFrame
)
from reportlab.lib.styles import getSampleStyleSheet as _orig_getSampleStyleSheet, ParagraphStyle

# Padronização universal SIGEIMA: Times New Roman, Tamanho 12, Espaçamento 1,5 (leading 18 pt)
_orig_ps_init = ParagraphStyle.__init__
def _sige_ps_init(self, name, parent=None, **kw):
    fn = kw.get('fontName', getattr(parent, 'fontName', 'Times-Roman'))
    if not fn or 'Times' not in fn:
        fn = 'Times-Roman'
    kw['fontName'] = fn
    kw['fontSize'] = 12
    kw['leading'] = 18
    _orig_ps_init(self, name, parent, **kw)
ParagraphStyle.__init__ = _sige_ps_init

class Paragraph(_ReportLabParagraph):
    """
    Parágrafo Padronizado do SIGEIMA:
    Substitui tags inline <font size="..."> para manter estritamente tamanho 12 pt.
    """
    def __init__(self, text, style, *args, **kwargs):
        if isinstance(text, str) and 'size=' in text.lower():
            text = re.sub(r'(?i)size\s*=\s*["\']?[0-9.]+(?:pt)?["\']?', 'size="12"', text)
        super().__init__(text, style, *args, **kwargs)

class TableStyle(_ReportLabTableStyle):
    """
    TableStyle Padronizado do SIGEIMA:
    Assegura que qualquer instrução FONTSIZE em tabelas utilize 12 pt e LEADING 18 pt.
    """
    def __init__(self, cmds=None):
        novos_cmds = []
        if cmds:
            for cmd in cmds:
                op = cmd[0]
                if op == 'FONTSIZE':
                    novos_cmds.append(('FONTSIZE', cmd[1], cmd[2], 12))
                    novos_cmds.append(('LEADING', cmd[1], cmd[2], 18))
                elif op == 'LEADING':
                    novos_cmds.append(('LEADING', cmd[1], cmd[2], 18))
                elif op == 'FONTNAME':
                    fn = cmd[3]
                    if not fn or 'Times' not in fn:
                        fn = 'Times-Roman'
                    novos_cmds.append(('FONTNAME', cmd[1], cmd[2], fn))
                else:
                    novos_cmds.append(cmd)
        super().__init__(novos_cmds)

    def add(self, *cmd):
        op = cmd[0]
        if op == 'FONTSIZE':
            super().add('FONTSIZE', cmd[1], cmd[2], 12)
            super().add('LEADING', cmd[1], cmd[2], 18)
        elif op == 'LEADING':
            super().add('LEADING', cmd[1], cmd[2], 18)
        elif op == 'FONTNAME':
            fn = cmd[3]
            if not fn or 'Times' not in fn:
                fn = 'Times-Roman'
            super().add('FONTNAME', cmd[1], cmd[2], fn)
        else:
            super().add(*cmd)

def getSampleStyleSheet():
    ss = _orig_getSampleStyleSheet()
    for s in ss.byName.values():
        if hasattr(s, 'fontName'):
            if not s.fontName or 'Times' not in s.fontName:
                s.fontName = 'Times-Roman'
        if hasattr(s, 'fontSize'):
            s.fontSize = 12
        if hasattr(s, 'leading'):
            s.leading = 18
    return ss

def padronizar_elementos_pdf(elements):
    """
    Garante que todos os elementos e tabelas respeitem:
    - Times New Roman
    - Tamanho 12 pt
    - Espaçamento 1,5 linhas (leading 18 pt)
    """
    for elem in elements:
        if isinstance(elem, _ReportLabParagraph):
            if hasattr(elem, 'style') and elem.style:
                s = elem.style
                if hasattr(s, 'fontName') and (not s.fontName or 'Times' not in s.fontName):
                    s.fontName = 'Times-Roman'
                if hasattr(s, 'fontSize'):
                    s.fontSize = 12
                if hasattr(s, 'leading'):
                    s.leading = 18
        elif isinstance(elem, Table):
            if hasattr(elem, '_cellvalues'):
                for row in elem._cellvalues:
                    for c in row:
                        if isinstance(c, _ReportLabParagraph):
                            if hasattr(c, 'style') and c.style:
                                if hasattr(c.style, 'fontName') and (not c.style.fontName or 'Times' not in c.style.fontName):
                                    c.style.fontName = 'Times-Roman'
                                if hasattr(c.style, 'fontSize'):
                                    c.style.fontSize = 12
                                if hasattr(c.style, 'leading'):
                                    c.style.leading = 18
                        elif isinstance(c, (list, tuple)):
                            padronizar_elementos_pdf(c)
        elif hasattr(elem, '_content') and isinstance(elem._content, (list, tuple)):
            padronizar_elementos_pdf(elem._content)
        elif hasattr(elem, 'Elements') and isinstance(elem.Elements, (list, tuple)):
            padronizar_elementos_pdf(elem.Elements)

class SimpleDocTemplate(_ReportLabSimpleDocTemplate):
    def build(self, flowables, **kwargs):
        padronizar_elementos_pdf(flowables)
        return super().build(flowables, **kwargs)

# Localização do Emblema Oficial da República de Moçambique
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.abspath(os.path.join(_BASE_DIR, '..', 'assets'))
EMBLEMA_PATH = os.path.join(ASSETS_DIR, 'emblema-mocambique.png')
if not os.path.exists(EMBLEMA_PATH):
    ALT_PATH = os.path.abspath(os.path.join(_BASE_DIR, '../../../../frontend/img/emblema-mocambique.png'))
    if os.path.exists(ALT_PATH):
        EMBLEMA_PATH = ALT_PATH

def obter_id_canonico_disciplina(txt):
    if not txt:
        return ''
    s = unicodedata.normalize('NFKD', str(txt)).encode('ASCII', 'ignore').decode('utf-8').lower().strip()
    words = re.findall(r'[a-z0-9]+', s)
    compact = ''.join(words)

    if (
        'tic' in words or 'tics' in words or compact in ('tic', 'tics') or
        'informatica' in words or 'tecnologiadeinformacao' in compact or
        'tecnologiasdeinformacao' in compact or 'tecnologiasdainformacao' in compact
    ):
        return 'tic'

    if 'matematica' in words or compact.startswith('matematica'):
        if 'aplicada' in words or 'aplicada' in compact:
            return 'matematica_aplicada'
        return 'matematica'

    if ('educacao' in words or 'ed' in words) and ('fisica' in words or 'fis' in words):
        return 'educacao_fisica'

    if 'fisica' in words or compact == 'fisica':
        return 'fisica'

    if (
        (('educacao' in words or 'ed' in words) and ('visual' in words or 'vis' in words)) or
        'desenho' in words or 'geometriadescritiva' in compact or
        compact in ('edvisual', 'ev', 'dgd')
    ):
        return 'educacao_visual'

    if 'filosofia' in words or 'filosofia' in compact:
        return 'filosofia'

    if 'quimica' in words or compact == 'quimica':
        return 'quimica'

    if 'biologia' in words or compact == 'biologia':
        return 'biologia'

    if 'geografia' in words or compact == 'geografia':
        return 'geografia'

    if 'historia' in words or compact == 'historia':
        return 'historia'

    if 'portugues' in words or compact == 'portugues' or compact == 'linguaportuguesa':
        return 'portugues'

    if 'ingles' in words or compact == 'ingles' or compact == 'linguainglesa':
        return 'ingles'

    if 'frances' in words or compact == 'frances' or compact == 'linguafrancesa':
        return 'frances'

    if 'empreendedorismo' in words or 'empreendedorismo' in compact:
        return 'empreendedorismo'

    if 'agropecuaria' in words or 'agropecuaria' in compact or 'agro' in words:
        return 'agropecuaria'

    if 'psicopedagogia' in words or 'psicopedagogia' in compact:
        return 'psicopedagogia'

    return compact

def obter_nome_completo_disciplina(txt):
    if not txt:
        return ''
    id_c = obter_id_canonico_disciplina(txt)
    mapa = {
        'portugues': 'Português',
        'ingles': 'Inglês',
        'frances': 'Francês',
        'historia': 'História',
        'geografia': 'Geografia',
        'biologia': 'Biologia',
        'fisica': 'Física',
        'quimica': 'Química',
        'matematica': 'Matemática',
        'matematica_aplicada': 'Matemática Aplicada',
        'filosofia': 'Introdução à Filosofia',
        'educacao_visual': 'Educação Visual',
        'educacao_fisica': 'Educação Física',
        'tic': 'Tecnologias de Informação e Comunicação',
        'empreendedorismo': 'Noções de Empreendedorismo',
        'agropecuaria': 'Agropecuária',
        'psicopedagogia': 'Psicopedagogia',
        'desenho': 'Desenho e Geometria Descritiva',
    }
    return mapa.get(id_c, str(txt).strip())

def match_disciplina(alvo, candidato):
    id_a = obter_id_canonico_disciplina(alvo)
    id_c = obter_id_canonico_disciplina(candidato)
    if not id_a or not id_c:
        return False
    return id_a == id_c

def gerar_qr_code_image(dados_url: str) -> io.BytesIO:
    qr = qrcode.QRCode(box_size=3, border=1)
    qr.add_data(dados_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer

def obter_tamanho_pagina(orientacao='portrait', padrao='portrait'):
    """Retorna o pagesize do ReportLab considerando orientacao explícita ou padrão."""
    ori = (orientacao or padrao).lower()
    if ori in ('landscape', 'horizontal'):
        return landscape(A4)
    return A4

MESES_PT = {
    1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril',
    5: 'Maio', 6: 'Junho', 7: 'Julho', 8: 'Agosto',
    9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'
}

def formatar_data_extenso_pt(dt=None):
    """Retorna a data por extenso em português moçambicano oficial."""
    if dt is None:
        dt = datetime.date.today()
    mes = MESES_PT.get(dt.month, str(dt.month))
    return f"{dt.day:02d} de {mes} de {dt.year}"

class PushToBottomSpacer(Flowable):
    """
    Espaçador vertical dinâmico que empurra rigorosamente os elementos de fecho,
    datação e assinaturas para ficarem a 1.0 cm da margem inferior da folha,
    assegurando que o documento ocupe exactamente 1 página sem transbordamentos.
    """
    def __init__(self, bottom_elements, min_spacing=0.15 * cm):
        super().__init__()
        self.bottom_elements = bottom_elements
        self.min_spacing = min_spacing
        self.width = 0
        self.height = 0

    def wrap(self, availWidth, availHeight):
        total_bottom_h = 0
        for elem in self.bottom_elements:
            if hasattr(elem, '_content'):
                for c in elem._content:
                    try:
                        _, ch = c.wrap(availWidth, availHeight)
                        total_bottom_h += ch
                    except Exception:
                        pass
            else:
                try:
                    _, h = elem.wrap(availWidth, availHeight)
                    total_bottom_h += h
                except Exception:
                    pass
        needed = availHeight - total_bottom_h
        if needed >= self.min_spacing:
            self.height = needed
        else:
            self.height = max(0, needed)
        return (0, self.height)

    def draw(self):
        pass

import base64
from reportlab.lib.utils import ImageReader

class DocumentoSemLogoError(ValueError):
    """Exceção levantada quando um documento tenta ser descarregado sem o logótipo oficial escolhido pela instituição."""
    pass

def extrair_bytes_de_imagem(img_ref):
    """
    Converte qualquer referência de imagem (Base64 data URI, raw base64, URL http/https, caminho de ficheiro) em bytes válidos.
    Valida a integridade da imagem via PIL.
    """
    if not img_ref:
        return None
    try:
        raw = None
        if isinstance(img_ref, bytes):
            raw = img_ref
        elif isinstance(img_ref, str):
            img_ref_str = img_ref.strip()
            if img_ref_str.startswith('data:image'):
                if ',' in img_ref_str:
                    _, b64data = img_ref_str.split(',', 1)
                    raw = base64.b64decode(b64data)
            elif img_ref_str.startswith(('http://', 'https://')):
                # Anti-SSRF: só imagens de servidores públicos por https, sem seguir redirecções e com limite de tamanho.
                import urllib.request
                from common.utils.url_segura import UrlInsegura, validar_url_publica, SemRedireccao
                try:
                    validar_url_publica(img_ref_str)
                except UrlInsegura:
                    return None
                req = urllib.request.Request(img_ref_str, headers={'User-Agent': 'SIGEIMA-Document-Renderer/1.0'})
                with urllib.request.build_opener(SemRedireccao).open(req, timeout=3) as resp:
                    raw = resp.read(10 * 1024 * 1024)
            elif os.path.exists(img_ref_str):
                with open(img_ref_str, 'rb') as f:
                    raw = f.read()
            else:
                # Verificar caminhos relativos ao frontend/img ou assets
                possiveis_caminhos = [
                    os.path.abspath(os.path.join(ASSETS_DIR, os.path.basename(img_ref_str))),
                    os.path.abspath(os.path.join(_BASE_DIR, '../../../../frontend', img_ref_str.lstrip('/'))),
                    os.path.abspath(os.path.join(_BASE_DIR, '../../../../frontend/img', os.path.basename(img_ref_str))),
                ]
                for p in possiveis_caminhos:
                    if os.path.exists(p):
                        with open(p, 'rb') as f:
                            raw = f.read()
                        break
                # Se ainda não encontrou e parece base64 puro sem cabeçalho
                if not raw and len(img_ref_str) > 50 and re.match(r'^[A-Za-z0-9+/=\r\n]+$', img_ref_str):
                    try:
                        raw = base64.b64decode(img_ref_str)
                    except Exception:
                        pass

        if raw:
            from PIL import Image as PILImage
            im = PILImage.open(io.BytesIO(raw))
            im.verify()
            return raw
    except Exception:
        pass
    return None

def obter_imagereader_para_reportlab(img_ref):
    raw = extrair_bytes_de_imagem(img_ref)
    if raw:
        try:
            return ImageReader(io.BytesIO(raw))
        except Exception:
            pass
    return None

def _obter_campo_escola(escola, campo, padrao=''):
    if not escola:
        return padrao
    if isinstance(escola, dict):
        return escola.get(campo, padrao) or padrao
    return getattr(escola, campo, padrao) or padrao

def resolver_logo_documento_escola(escola):
    """
    Resolve o logótipo oficial que a instituição escolheu para usar em documentos.
    Retorna uma tupla: (logo_bytes: bytes, image_reader: ImageReader, mime_type: str, nome: str)
    
    Regra Mandatória: Nenhum documento deve ser descarregado sem o logótipo que a instituição terá escolhido para usar em documentos.
    Se não for possível resolver um logótipo válido e carregável, retorna (None, None, None, None).
    """
    # Sem escola indicada usa-se o Emblema Nacional: nunca o logótipo de outra instituição.
    if not escola:
        if os.path.exists(EMBLEMA_PATH):
            try:
                with open(EMBLEMA_PATH, 'rb') as f:
                    emblema_bytes = f.read()
                return emblema_bytes, ImageReader(io.BytesIO(emblema_bytes)), 'image/png', 'Emblema Nacional'
            except Exception:
                pass
        return None, None, None, None

    def _obter_val(chave, padrao=None):
        if isinstance(escola, dict):
            return escola.get(chave, padrao)
        return getattr(escola, chave, padrao)

    escolhido = identidade_visual.escolha(escola, 'cabecalho')
    if escolhido:
        especie, ref = escolhido
        if especie == identidade_visual.EMBLEMA and os.path.exists(EMBLEMA_PATH):
            with open(EMBLEMA_PATH, 'rb') as f:
                b = f.read()
            return b, ImageReader(io.BytesIO(b)), 'image/png', 'Emblema Nacional'
        img_bytes = extrair_bytes_de_imagem(ref) if ref else None
        if img_bytes:
            return img_bytes, ImageReader(io.BytesIO(img_bytes)), 'image/png', 'Logótipo da Instituição'

    usar_emblema_raw = _obter_val('usar_emblema_nacional', True)
    if isinstance(usar_emblema_raw, str):
        usar_emblema = usar_emblema_raw.strip().lower() not in ('false', '0', 'nao', 'não', 'no')
    elif usar_emblema_raw is None:
        usar_emblema = True
    else:
        usar_emblema = bool(usar_emblema_raw)

    modo_logo = str(_obter_val('modo_uso_logo', 'DOCUMENTOS') or 'DOCUMENTOS').upper()
    custom_logo_ref = _obter_val('logo_url') or _obter_val('logo_base64') or _obter_val('logo')

    # Caso 1: A instituição escolheu usar Logótipo Próprio nos Documentos
    # (!usar_emblema e modo_logo permite documentos)
    if not usar_emblema and modo_logo in ('DOCUMENTOS', 'DOCUMENTOS_E_MARCA_DAGUA'):
        if custom_logo_ref:
            img_bytes = extrair_bytes_de_imagem(custom_logo_ref)
            if img_bytes:
                try:
                    return img_bytes, ImageReader(io.BytesIO(img_bytes)), 'image/png', 'Logótipo da Instituição'
                except Exception:
                    pass
        # A instituição desmarcou o emblema para usar logótipo próprio mas não tem imagem válida!
        # Bloquear emissão: nenhum documento sem o logótipo escolhido pela instituição!
        return None, None, None, None

    # Caso 2: A instituição escolheu usar o Emblema Nacional Oficial
    if usar_emblema and modo_logo in ('DOCUMENTOS', 'DOCUMENTOS_E_MARCA_DAGUA'):
        if os.path.exists(EMBLEMA_PATH):
            try:
                with open(EMBLEMA_PATH, 'rb') as f:
                    b = f.read()
                return b, ImageReader(io.BytesIO(b)), 'image/png', 'Emblema Nacional'
            except Exception:
                pass

    # Caso 3: Fallback padrão se usar_emblema for True
    if usar_emblema and os.path.exists(EMBLEMA_PATH):
        try:
            with open(EMBLEMA_PATH, 'rb') as f:
                b = f.read()
            return b, ImageReader(io.BytesIO(b)), 'image/png', 'Emblema Nacional'
        except Exception:
            pass

    return None, None, None, None

def resolver_marca_dagua_escola(escola):
    if not escola:
        return ImageReader(EMBLEMA_PATH) if os.path.exists(EMBLEMA_PATH) else None

    def _obter_val(chave, padrao=None):
        if isinstance(escola, dict):
            return escola.get(chave, padrao)
        return getattr(escola, chave, padrao)

    escolhido = identidade_visual.escolha(escola, 'marca_dagua')
    if escolhido:
        especie, ref = escolhido
        if especie == identidade_visual.NENHUM:
            return None
        if especie == identidade_visual.EMBLEMA:
            return ImageReader(EMBLEMA_PATH) if os.path.exists(EMBLEMA_PATH) else None
        r = obter_imagereader_para_reportlab(ref)
        if r:
            return r

    modo_md = _obter_val('marca_dagua_modo', 'EMBLEMA_NACIONAL') or 'EMBLEMA_NACIONAL'
    modo_logo = _obter_val('modo_uso_logo', 'DOCUMENTOS') or 'DOCUMENTOS'

    if modo_md == 'NENHUM':
        return None

    # Possibilidade 1: Usar só e só como marca de água (específico)
    if modo_md == 'ESPECIFICA' or modo_logo == 'APENAS_MARCA_DAGUA':
        md_img = _obter_val('marca_dagua_url') or _obter_val('marca_dagua_base64')
        if md_img:
            r = obter_imagereader_para_reportlab(md_img)
            if r:
                return r

    # Possibilidade 2: Uso nos documentos e marca de água
    if modo_logo == 'DOCUMENTOS_E_MARCA_DAGUA' or modo_md == 'MESMO_LOGO':
        logo_img = _obter_val('logo_url') or _obter_val('logo_base64') or _obter_val('logo')
        if logo_img:
            r = obter_imagereader_para_reportlab(logo_img)
            if r:
                return r

    if os.path.exists(EMBLEMA_PATH):
        return ImageReader(EMBLEMA_PATH)
    return None

COR_MOLDURA = '#1E3A8A'          # azul institucional (o mesmo das tabelas)
MOLDURA_LINHA_EXTERIOR = 0.6 * cm         # 6 mm do bordo do papel
MOLDURA_LINHA_INTERIOR = 0.96 * cm        # 9,6 mm do bordo do papel
MOLDURA_CENTRO_LOSANGOS = 0.78 * cm       # a faixa de losangos fica a 7,8 mm do bordo
MOLDURA_LOSANGO_METADE = 0.11 * cm        # meia diagonal: losangos de 2,2 mm
MOLDURA_PASSO_LOSANGOS = 0.46 * cm        # distancia desejada entre losangos
MOLDURA_RESERVA = 1.15 * cm               # o conteudo da pagina fica a pelo menos 11,5 mm do bordo


def centros_losangos_moldura(largura, altura):
    """Centros (x, y) dos losangos da moldura de uma pagina `largura` x `altura` (pontos).

    Percorre os quatro lados com passo uniforme (o mais proximo de 4,6 mm), com um losango em cada
    canto; funciona em A4 vertical e horizontal.
    """
    c = MOLDURA_CENTRO_LOSANGOS
    n_h = max(1, round((largura - 2 * c) / MOLDURA_PASSO_LOSANGOS))
    n_v = max(1, round((altura - 2 * c) / MOLDURA_PASSO_LOSANGOS))
    passo_h = (largura - 2 * c) / n_h
    passo_v = (altura - 2 * c) / n_v
    pontos = []
    for k in range(n_h + 1):
        x = c + k * passo_h
        pontos.append((x, c))
        pontos.append((x, altura - c))
    for k in range(1, n_v):
        y = c + k * passo_v
        pontos.append((c, y))
        pontos.append((largura - c, y))
    return pontos


def desenhar_moldura_losangos(canvas, largura, altura):
    """Moldura oficial «Losangos»: linha exterior fina (1 pt), faixa de pequenos losangos e linha interior (0,6 pt), em azul institucional.

    Cabe na margem de 1 cm das paginas A4; so desenha vectores (sem imagens), por isso mantem-se nitida a
    qualquer ampliacao e na fotocopia a preto e branco.
    """
    cor = colors.HexColor(COR_MOLDURA)
    canvas.setStrokeColor(cor)
    canvas.setFillColor(cor)
    e = MOLDURA_LINHA_EXTERIOR
    canvas.setLineWidth(1.0)
    canvas.rect(e, e, largura - 2 * e, altura - 2 * e, stroke=1, fill=0)
    i = MOLDURA_LINHA_INTERIOR
    canvas.setLineWidth(0.6)
    canvas.rect(i, i, largura - 2 * i, altura - 2 * i, stroke=1, fill=0)
    m = MOLDURA_LOSANGO_METADE
    caminho = canvas.beginPath()
    for x, y in centros_losangos_moldura(largura, altura):
        caminho.moveTo(x, y - m)
        caminho.lineTo(x + m, y)
        caminho.lineTo(x, y + m)
        caminho.lineTo(x - m, y)
        caminho.close()
    canvas.drawPath(caminho, stroke=0, fill=1)


def desenhar_moldura_e_marca_dagua(canvas, doc, moldura='simples', marca_dagua=True, escola=None):
    """
    Desenha no canvas do ReportLab a moldura periférica oficial e a marca d'água central.
    - moldura 'simples' ou 'dupla' (certificados, declarações, boletins...): a moldura oficial «Losangos»
      (ver `desenhar_moldura_losangos`); os dois nomes mantêm-se para não mexer nos pontos de chamada.
    - moldura=None ou 'nenhuma': sem moldura.
    A moldura cabe na margem de 1.0 cm dos documentos. A escola pode escolher, em Definições, os documentos
    que a levam: sem escolha leva-a (excepto o recibo); com «Não» este documento sai sem moldura.
    """
    canvas.saveState()
    width, height = doc.pagesize

    escolha = identidade_visual.moldura_escolha(escola)
    if escolha is None:   # sem escolha da escola: o recibo não leva moldura, os restantes levam
        escolha = identidade_visual.tipo_actual() not in identidade_visual.SEM_MOLDURA_POR_OMISSAO
    if moldura and moldura != 'nenhuma' and escolha:
        desenhar_moldura_losangos(canvas, width, height)
        identidade_visual.moldura_tratada()

    # Marca d'água suave no centro
    if marca_dagua:
        identidade_visual.marca_tratada()
        img_reader = resolver_marca_dagua_escola(escola)
        if img_reader:
            try:
                canvas.setFillAlpha(0.08)
                wm_size = 9.5 * cm
                canvas.drawImage(
                    img_reader,
                    (width - wm_size) / 2.0,
                    (height - wm_size) / 2.0,
                    width=wm_size,
                    height=wm_size,
                    mask='auto',
                    preserveAspectRatio=True
                )
            except Exception:
                pass

    canvas.restoreState()

def gerar_cabecalho_mec(styles, escola_nome, provincia, distrito, compacto=False, escola=None, tamanhos=None):
    """Gera o cabeçalho padrão com emblema/logótipo no topo.

    `tamanhos` = (letra dos títulos, letra das restantes linhas, lado do logótipo): letras menores, respeitadas
    como pedidas, para quem precisa do cabeçalho em menos altura (recibo em duplicado).
    """
    elements = []
    img_sz = 1.0 * cm if compacto else 1.3 * cm
    paragrafo, estilo = Paragraph, ParagraphStyle
    if tamanhos:
        paragrafo, estilo = _paragrafo_denso, _estilo_denso
        img_sz = tamanhos[2]
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )

    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=img_sz, height=img_sz))
        elements.append(Spacer(1, 0.08 * cm if compacto else 0.15 * cm))
    except Exception:
        pass

    style_center_bold = estilo(
        'CenterBold', parent=styles['Normal'], alignment=1,
        fontSize=tamanhos[0] if tamanhos else (9.5 if compacto else 11),
        leading=tamanhos[0] * 1.18 if tamanhos else (11.5 if compacto else 14), fontName='Times-Bold'
    )
    style_center = estilo(
        'Center', parent=styles['Normal'], alignment=1,
        fontSize=tamanhos[1] if tamanhos else (8.5 if compacto else 9.5),
        leading=tamanhos[1] * 1.18 if tamanhos else (10.5 if compacto else 12), fontName='Times-Roman'
    )

    prov_str = (provincia or 'Inhambane').upper()
    dist_str = (distrito or 'Massinga').upper()

    elements.append(paragrafo("REPÚBLICA DE MOÇAMBIQUE", style_center_bold))
    elements.append(paragrafo("MINISTÉRIO DA EDUCAÇÃO E CULTURA", style_center_bold))
    elements.append(paragrafo(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {prov_str}", style_center))
    elements.append(paragrafo(f"SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {dist_str}", style_center))
    elements.append(paragrafo(escola_nome.upper(), style_center_bold))
    elements.append(Spacer(1, 0.12 * cm if compacto else 0.25 * cm))
    return elements

# Compatibilidade retroativa:
gerar_cabecalho_minedh = gerar_cabecalho_mec

# ==================== 1. PAUTA OFICIAL DA TURMA (HORIZONTAL / LANDSCAPE) ====================

def _estilo_denso(name, parent=None, **kw):
    """ParagraphStyle que respeita fontSize/leading pedidos (o construtor global força 12/18 pt)."""
    st = ParagraphStyle.__new__(ParagraphStyle)
    kw.setdefault('fontName', 'Times-Roman')
    _orig_ps_init(st, name, parent, **kw)
    return st


class ParagrafoVertical(Flowable):
    """Título de coluna estreita escrito na vertical (de baixo para cima), numa só linha, sem partir palavras."""
    def __init__(self, texto, font='Times-Bold', size=6.0, color=colors.black, max_altura=2.8 * cm, min_size=4.6):
        super().__init__()
        self.texto = re.sub(r'<[^>]+>', '', str(texto or '')).strip()
        self.font = font
        self.size = size
        self.color = color
        self.max_altura = max_altura
        self.min_size = min_size

    def _ajustar(self):
        from reportlab.pdfbase.pdfmetrics import stringWidth
        tam, txt = self.size, self.texto
        while stringWidth(txt, self.font, tam) > self.max_altura and tam > self.min_size:
            tam -= 0.2
        while txt and stringWidth(txt, self.font, tam) > self.max_altura:
            txt = txt[:-2].rstrip() + '…' if len(txt) > 2 else ''
        return tam, txt

    def wrap(self, availWidth, availHeight):
        from reportlab.pdfbase.pdfmetrics import stringWidth
        self._tam, self._txt = self._ajustar()
        self.width = availWidth
        self.height = stringWidth(self._txt, self.font, self._tam) + 2
        return self.width, self.height

    def draw(self):
        self.canv.saveState()
        self.canv.setFillColor(self.color)
        self.canv.setFont(self.font, self._tam)
        self.canv.translate(self.width / 2.0 + self._tam * 0.3, 1)
        self.canv.rotate(90)
        self.canv.drawString(0, 0, self._txt)
        self.canv.restoreState()


def _paragrafo_denso(texto, style):
    """Parágrafo que mantém o tamanho do estilo (a padronização global forçaria 12 pt em tabelas densas)."""
    return ParagrafoCompacto(texto, style.fontName, style.fontSize, style.leading, style.alignment, style.textColor)


@documento('pauta')
def gerar_pauta_pdf(turma, escola, periodo, ano_letivo, dados_alunos, disciplinas, orientacao='landscape') -> bytes:
    # Pauta densa: texto pequeno real e TableStyle original (sem forçar 12 pt, que partia os cabeçalhos em letras soltas)
    Paragraph = _paragrafo_denso
    TableStyle = _ReportLabTableStyle
    ParagraphStyle = _estilo_denso
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='landscape')

    # Margens estreitas (0.5cm) para garantir largura util maxima de 28.7cm no A4 Paisagem
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=0.5 * cm,
        leftMargin=0.5 * cm,
        topMargin=0.5 * cm,
        bottomMargin=0.6 * cm
    )
    styles = getSampleStyleSheet()
    elements = []

    # 1. Logótipo Oficial Escolhido pela Instituição no Topo
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=1.1 * cm, height=1.1 * cm))
        elements.append(Spacer(1, 0.08 * cm))
    except Exception:
        pass

    style_hdr_rep = ParagraphStyle('PHdrRep', alignment=1, fontSize=10, leading=12, fontName='Times-Bold')
    style_hdr_gov = ParagraphStyle('PHdrGov', alignment=1, fontSize=7.5, leading=9.5, fontName='Times-Roman')
    style_hdr_esc = ParagraphStyle('PHdrEsc', alignment=1, fontSize=10, leading=12, fontName='Times-Bold')

    prov_str = (getattr(escola, 'provincia', '') or 'Inhambane').upper()
    dist_str = (getattr(escola, 'distrito', '') or 'Morrumbene').upper()
    esc_nome = (getattr(escola, 'nome', '') or 'Escola Secundaria').upper()

    elements.append(Paragraph("REPÚBLICA DE MOÇAMBIQUE", style_hdr_rep))
    elements.append(Paragraph(f"GOVERNO DA PROVÍNCIA DE {prov_str} | DISTRITO DE {dist_str}", style_hdr_gov))
    elements.append(Paragraph(esc_nome, style_hdr_esc))
    elements.append(Spacer(1, 0.10 * cm))

    # Titulo da Pauta Oficial
    style_pauta_title = ParagraphStyle(
        'PPautaTitle', alignment=1, fontSize=10.5, leading=12.5, fontName='Times-Bold',
        textColor=colors.HexColor('#4338ca')
    )
    # 1.º Ciclo, classe de exame (7.ª–9.ª): é a Pauta de Frequência, com resultado por secção
    freq_1c = any('resultado_frequencia' in a for a in dados_alunos)
    titulo_pauta = "PAUTA DE FREQUÊNCIA" if freq_1c else "PAUTA OFICIAL DE APROVEITAMENTO PEDAGÓGICO"
    elements.append(Paragraph(f"{titulo_pauta} — ANO LECTIVO {ano_letivo or 2026}", style_pauta_title))

    # Subtitulo com dados da Turma
    dt_nome = turma.director_turma.nome if getattr(turma, 'director_turma', None) else ""
    turma_nome = turma.nome if getattr(turma, 'nome', None) else '10ª Classe A'
    grau_ano = turma.grau_ano if getattr(turma, 'grau_ano', None) else '10ª Classe'
    turno = turma.turno if getattr(turma, 'turno', None) else 'MANHA'

    style_pauta_sub = ParagraphStyle('PPautaSub', alignment=1, fontSize=8, leading=10, fontName='Times-Roman')
    elements.append(Paragraph(f"Turma: <b>{turma_nome}</b> | Classe: <b>{grau_ano}</b> | Turno: <b>{turno}</b> | Director de Turma: <b>{dt_nome}</b>", style_pauta_sub))
    elements.append(Spacer(1, 0.25 * cm))

    # 2. Tabela Oficial da Pauta com Encaixe Milimetrico
    n_discs = max(len(disciplinas), 1)
    # Números maiores e legíveis: o corpo da pauta cresce até caber na largura útil (ajuste pelo nº de disciplinas)
    _sz = 9.5 if n_discs <= 8 else (8.5 if n_discs <= 10 else (7.5 if n_discs <= 14 else 7.0))
    font_disc_sz = _sz - 1.0
    lead_disc = font_disc_sz + 1.5

    sh_num = ParagraphStyle('HN', fontName='Times-Bold', fontSize=_sz - 1.5, leading=_sz, alignment=1)
    sh_nome = ParagraphStyle('HNome', fontName='Times-Bold', fontSize=_sz - 0.5, leading=_sz + 1, alignment=0)
    sh_gen = ParagraphStyle('HG', fontName='Times-Bold', fontSize=_sz - 1.5, leading=_sz, alignment=1)
    sh_disc = ParagraphStyle('HD', fontName='Times-Bold', fontSize=font_disc_sz, leading=lead_disc, alignment=1, textColor=colors.HexColor('#4338ca'))
    sh_meds = ParagraphStyle('HM', fontName='Times-Bold', fontSize=_sz - 2.0, leading=_sz - 0.5, alignment=1)
    sh_white = ParagraphStyle('HW', fontName='Times-Bold', fontSize=_sz - 1.5, leading=_sz, alignment=1, textColor=colors.white)
    sh_sub = ParagraphStyle('HS', fontName='Times-Roman', fontSize=(6.5 if n_discs <= 8 else 5.5), leading=(7.5 if n_discs <= 8 else 6.5), alignment=1)

    st_num = ParagraphStyle('TNum', fontName='Times-Roman', fontSize=_sz, leading=_sz + 1.5, alignment=1)
    st_nome = ParagraphStyle('TN', fontName='Times-Bold', fontSize=_sz, leading=_sz + 1.5, alignment=0)
    st_c = ParagraphStyle('TC', fontName='Times-Roman', fontSize=_sz, leading=_sz + 1.5, alignment=1)
    st_red = ParagraphStyle('TR', fontName='Times-Bold', fontSize=_sz, leading=_sz + 1.5, alignment=1, textColor=colors.HexColor('#dc2626'))
    st_bold = ParagraphStyle('TB', fontName='Times-Bold', fontSize=_sz, leading=_sz + 1.5, alignment=1)
    st_res_rep = ParagraphStyle('TRRep', fontName='Times-Bold', fontSize=_sz - 2.0, leading=_sz - 0.5, alignment=1, textColor=colors.HexColor('#dc2626'))
    st_res_apr = ParagraphStyle('TRApr', fontName='Times-Bold', fontSize=_sz - 2.0, leading=_sz - 0.5, alignment=1, textColor=colors.HexColor('#111827'))

    # Header Row 1 (com Nº de Ordem, Nome Completo e Gén)
    row1 = [
        Paragraph('Nº', sh_num),
        Paragraph('Nome Completo do Aluno', sh_nome),
        Paragraph('Gén', sh_gen)
    ]
    for d in disciplinas:
        raw_disc = getattr(d, 'nome', None) or getattr(d, 'codigo', None) or str(d)
        nome_disc_completo = obter_nome_completo_disciplina(raw_disc)
        row1.extend([Paragraph(nome_disc_completo, sh_disc), '', '', ''])

    row1.extend([
        Paragraph('Médias Trimestrais', sh_meds), '', '',
        Paragraph('Disciplinas Negativas', sh_meds), '', '', '',
        Paragraph('Média Geral', sh_white),
        Paragraph('Resultado', sh_white)
    ])

    # Header Row 2
    row2 = ['', '', '']
    for _ in disciplinas:
        row2.extend([
            Paragraph('1º', sh_sub), Paragraph('2º', sh_sub), Paragraph('3º', sh_sub), Paragraph('MFD', sh_sub)
        ])
    row2.extend([
        Paragraph('1º', sh_sub), Paragraph('2º', sh_sub), Paragraph('3º', sh_sub),
        Paragraph('1º', sh_sub), Paragraph('2º', sh_sub), Paragraph('3º', sh_sub), Paragraph('Total', sh_sub),
        '', ''
    ])

    table_data = [row1, row2]

    # Estilos da Tabela
    table_styles = [
        ('SPAN', (0, 0), (0, 1)),
        ('SPAN', (1, 0), (1, 1)),
        ('SPAN', (2, 0), (2, 1)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('TOPPADDING', (0, 0), (-1, -1), 2.4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.4),
        ('LEFTPADDING', (0, 0), (-1, -1), 0.5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0.5),
    ]

    col_idx = 3
    for _ in disciplinas:
        table_styles.append(('SPAN', (col_idx, 0), (col_idx + 3, 0)))
        table_styles.append(('BACKGROUND', (col_idx, 0), (col_idx + 3, 0), colors.HexColor('#eef2ff')))
        table_styles.append(('BACKGROUND', (col_idx + 3, 1), (col_idx + 3, -1), colors.HexColor('#f8fafc')))
        table_styles.append(('LINEAFTER', (col_idx + 3, 0), (col_idx + 3, -2), 1.4, colors.HexColor('#1e3a8a')))
        col_idx += 4

    table_styles.append(('LINEAFTER', (2, 0), (2, -2), 1.4, colors.HexColor('#1e3a8a')))
    table_styles.append(('LINEBELOW', (0, 1), (-1, 1), 1.4, colors.HexColor('#c9a227')))
    table_styles.append(('BOX', (0, 0), (-1, -1), 1.4, colors.HexColor('#1e3a8a')))
    table_styles.append(('LINEAFTER', (col_idx + 2, 0), (col_idx + 2, -2), 1.4, colors.HexColor('#1e3a8a')))
    table_styles.append(('LINEAFTER', (col_idx + 6, 0), (col_idx + 6, -2), 1.4, colors.HexColor('#1e3a8a')))
    # Medias Trimestrais SPAN
    table_styles.append(('SPAN', (col_idx, 0), (col_idx + 2, 0)))
    table_styles.append(('BACKGROUND', (col_idx, 0), (col_idx + 2, 0), colors.HexColor('#f1f5f9')))
    col_idx += 3

    # Disciplinas Negativas SPAN
    table_styles.append(('SPAN', (col_idx, 0), (col_idx + 3, 0)))
    table_styles.append(('BACKGROUND', (col_idx, 0), (col_idx + 3, 0), colors.HexColor('#f1f5f9')))
    col_idx += 4

    # Media Geral SPAN
    med_col = col_idx
    table_styles.append(('SPAN', (med_col, 0), (med_col, 1)))
    table_styles.append(('BACKGROUND', (med_col, 0), (med_col, 1), colors.HexColor('#4f46e5')))

    # Resultado SPAN
    res_col = col_idx + 1
    table_styles.append(('SPAN', (res_col, 0), (res_col, 1)))
    table_styles.append(('BACKGROUND', (res_col, 0), (res_col, 1), colors.HexColor('#1e293b')))

    # Linhas de Alunos
    for idx, a in enumerate(dados_alunos):
        num_aluno = a.get('numero') or (idx + 1)
        nome_completo = a.get('nomeCompleto') or a.get('nome', '')
        gen = (a.get('genero') or 'M').upper()
        gen_color = '#0284c7' if gen.startswith('F') else '#334155'
        gen_html = f'<font color="{gen_color}"><b>{gen[:1]}</b></font>'

        row = [
            Paragraph(str(num_aluno), st_num),
            Paragraph(nome_completo, st_nome),
            Paragraph(gen_html, st_c)
        ]

        nd_dict = a.get('notasDisciplinas', {})
        for d in disciplinas:
            d_id = str(getattr(d, 'id', d))
            d_cod = str(getattr(d, 'codigo', d))
            d_nome = str(getattr(d, 'nome', d))
            nd = nd_dict.get(d_cod) or nd_dict.get(d_id) or nd_dict.get(d_nome) or {}

            for chave in ['t1', 't2', 't3', 'mfd']:
                val = nd.get(chave)
                if val is not None and str(val) not in ('-', '---', ''):
                    try:
                        num = round(float(val))
                        val_style = st_red if num < 10 else st_c
                        row.append(Paragraph(str(num), val_style))
                    except Exception:
                        row.append(Paragraph(str(val), st_c))
                else:
                    row.append(Paragraph('-', st_c))

        meds = a.get('mediasTrimestrais', {})
        for m_k in ['t1', 't2', 't3']:
            mv = meds.get(m_k)
            if mv is not None and str(mv) not in ('-', '---', ''):
                try:
                    num = round(float(mv))
                    m_style = st_red if num < 10 else st_c
                    row.append(Paragraph(str(num), m_style))
                except Exception:
                    row.append(Paragraph(str(mv), st_c))
            else:
                row.append(Paragraph('-', st_c))

        negs = a.get('negativas', {})
        for n_k in ['t1', 't2', 't3', 'fimDoAno']:
            nv = negs.get(n_k, 0)
            if nv is not None and str(nv) not in ('-', '---', ''):
                try:
                    num = int(nv)
                    n_style = st_red if num > 0 else st_c
                    row.append(Paragraph(str(num), n_style))
                except Exception:
                    row.append(Paragraph(str(nv), st_c))
            else:
                row.append(Paragraph('0', st_c))

        mg = a.get('media_geral') if a.get('media_geral') is not None else a.get('mediaFinalGeral')
        if mg is not None and str(mg) not in ('-', '---', ''):
            try:
                num = round(float(mg))
                mg_style = st_red if num < 10 else st_bold
                row.append(Paragraph(str(num), mg_style))
            except Exception:
                row.append(Paragraph(str(mg), st_bold))
        else:
            row.append(Paragraph('-', st_bold))

        res_str = str(a.get('resultado') or a.get('resultadoFinal', 'Aprovado')).strip()
        if freq_1c:
            linhas_rf = (a.get('resultado_frequencia') or {}).get('linhas') or []
            if not linhas_rf:
                row.append(Paragraph('Pendente', st_c))
            else:
                html_rf = '<br/>'.join(
                    (f'<font color="#dc2626">{l}</font>' if l.startswith(('Exclu', 'Reprov')) else l)
                    for l in linhas_rf)
                row.append(Paragraph(html_rf, st_res_apr))
        elif res_str in ('Reprovado', 'R', 'Excluído'):
            row.append(Paragraph('Reprovado', st_res_rep))
        elif res_str in ('Aprovado', 'A'):
            row.append(Paragraph('Aprovado', st_res_apr))
        else:
            row.append(Paragraph(res_str, st_c))

        table_data.append(row)

    # 3. Calculo Dinamico Milimetrico e Auto-Ajuste em Funcao do Conteudo: soma EXATA = 28.7cm (A4 Paisagem sem cortes)
    util_cm = 28.7
    util_total = util_cm * cm

    max_nome_len = max((len(a.get('nomeCompleto') or a.get('nome') or '') for a in dados_alunos), default=20)
    if n_discs <= 8:
        w_nome = min(5.4 * cm, max(4.0 * cm, max_nome_len * 0.15 * cm))
        w_num = 0.75 * cm
        w_gen = 0.60 * cm
        w_med_col = 0.60 * cm
        w_neg_col = 0.55 * cm
        w_mg = 1.00 * cm
        w_res = 1.60 * cm
    elif n_discs <= 11:
        w_nome = min(4.6 * cm, max(3.6 * cm, max_nome_len * 0.13 * cm))
        w_num = 0.70 * cm
        w_gen = 0.55 * cm
        w_med_col = 0.55 * cm
        w_neg_col = 0.50 * cm
        w_mg = 0.90 * cm
        w_res = 1.50 * cm
    else:
        w_nome = min(3.8 * cm, max(3.1 * cm, max_nome_len * 0.10 * cm))
        w_num = 0.65 * cm
        w_gen = 0.50 * cm
        w_med_col = 0.50 * cm
        w_neg_col = 0.45 * cm
        w_mg = 0.85 * cm
        w_res = 1.40 * cm

    if freq_1c:
        w_res = max(w_res, 3.2 * cm)  # «Admitido: CCS, MCN» / «Aprovado: AP» cabem inteiros
    espaco_fixo = w_num + w_nome + w_gen + (w_med_col * 3) + (w_neg_col * 4) + w_mg + w_res
    resto_discs = util_total - espaco_fixo
    w_subdisc = resto_discs / (n_discs * 4)

    col_widths = [w_num, w_nome, w_gen]
    for _ in disciplinas:
        col_widths.extend([w_subdisc, w_subdisc, w_subdisc, w_subdisc])
    col_widths.extend([w_med_col, w_med_col, w_med_col])
    col_widths.extend([w_neg_col, w_neg_col, w_neg_col, w_neg_col])
    col_widths.extend([w_mg, w_res])

    # Linha Oficial de Resumo Estatistico da Pauta no Rodape da Tabela
    tot_al = len(dados_alunos)
    aprov_n = sum(1 for a in dados_alunos if str(a.get('resultado') or a.get('resultadoFinal', '')).startswith('Aprov'))
    reprov_n = sum(1 for a in dados_alunos if str(a.get('resultado') or a.get('resultadoFinal', '')).startswith('Reprov'))
    h_n = sum(1 for a in dados_alunos if (a.get('genero') or '').upper() == 'M')
    m_n = sum(1 for a in dados_alunos if (a.get('genero') or '').upper().startswith('F'))
    pct_aprov = round(aprov_n / tot_al * 100, 1) if tot_al > 0 else 0.0
    pct_reprov = round(reprov_n / tot_al * 100, 1) if tot_al > 0 else 0.0

    st_resumo = ParagraphStyle('TPautaResumo', fontName='Times-Bold', fontSize=_sz - 1.0, leading=_sz + 0.5, alignment=0)
    if freq_1c:
        adm_n = sum(1 for a in dados_alunos if (a.get('resultado_frequencia') or {}).get('situacao') == 'Admitido')
        exc_n = sum(1 for a in dados_alunos if (a.get('resultado_frequencia') or {}).get('situacao') == 'Excluído')
        txt_resumo = (
            f"Total Inscritos: <b>{tot_al}</b> (H: {h_n} | M: {m_n}) | "
            f"Avaliados: <b>{tot_al}</b> | Admitidos: <b>{adm_n}</b> | Excluídos: <b>{exc_n}</b>"
        )
    else:
        txt_resumo = (
            f"Total Inscritos: <b>{tot_al}</b> (H: {h_n} | M: {m_n}) | "
            f"Avaliados: <b>{tot_al}</b> | "
            f"Aprovados: <b>{aprov_n}</b> ({pct_aprov}%) | "
            f"Reprovados: <b>{reprov_n}</b> ({pct_reprov}%)"
        )
    r_resumo = [Paragraph(txt_resumo, st_resumo)] + [''] * (len(col_widths) - 1)
    table_data.append(r_resumo)
    r_resumo_idx = len(table_data) - 1
    table_styles.append(('SPAN', (0, r_resumo_idx), (-1, r_resumo_idx)))
    table_styles.append(('BACKGROUND', (0, r_resumo_idx), (-1, r_resumo_idx), colors.HexColor('#f1f5f9')))
    table_styles.append(('LEFTPADDING', (0, r_resumo_idx), (-1, r_resumo_idx), 4))

    t = Table(table_data, colWidths=col_widths, repeatRows=2)
    t.setStyle(TableStyle(table_styles))
    elements.append(t)
    elements.append(Spacer(1, 0.4 * cm))

    # Assinaturas da Pauta (3 colunas: DT, DAP, Diretor)
    dap_nome = getattr(escola, 'dap_nome', '') or ''
    dir_nome = getattr(escola, 'director_nome', '') or ''

    sig_data = [
        ["______________________________", "______________________________", "______________________________"],
        ["O Director de Turma", "O Director Pedagógico (DAP)", "O Director da Escola"],
        [dt_nome, dap_nome, dir_nome]
    ]
    w_sig = (util_cm / 3.0) * cm
    t_sig = Table(sig_data, colWidths=[w_sig, w_sig, w_sig])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(KeepTogether(t_sig))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


# ==================== 1.1 PAUTA DE EXAMES OFICIAIS (LANDSCAPE) ====================

@documento('pauta')
def gerar_pauta_exames_pdf(dados_pauta, escola, ano_letivo='2026', orientacao='landscape') -> bytes:
    """
    Gera o PDF oficial da Pauta de Exames no formato A4 Paisagem (Landscape)
    respeitando integralmente a estrutura curricular e o modelo oficial do MEC.
    """
    Paragraph = _paragrafo_denso
    TableStyle = _ReportLabTableStyle
    ParagraphStyle = _estilo_denso
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='landscape')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=0.6 * cm,
        leftMargin=0.6 * cm,
        topMargin=0.6 * cm,
        bottomMargin=0.8 * cm
    )
    elements = []

    esc_obj = escola or dados_pauta.get('escola', {})

    # Logótipo Oficial Escolhido pela Instituição
    logo_bytes, _, _, _ = resolver_logo_documento_escola(esc_obj)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=1.1 * cm, height=1.1 * cm))
        elements.append(Spacer(1, 0.1 * cm))
    except Exception:
        pass
    if isinstance(esc_obj, dict):
        esc_nome = esc_obj.get('nome') or 'Escola Secundária de Massinga'
        prov_str = esc_obj.get('provincia') or 'Inhambane'
        dist_str = esc_obj.get('distrito') or 'Massinga'
    else:
        esc_nome = getattr(esc_obj, 'nome', '') or 'Escola Secundária de Massinga'
        prov_str = getattr(esc_obj, 'provincia', '') or 'Inhambane'
        dist_str = getattr(esc_obj, 'distrito', '') or 'Massinga'

    esc_nome_clean = esc_nome.strip()
    if not esc_nome_clean.upper().startswith('ESCOLA') and not esc_nome_clean.upper().startswith('INSTITUTO'):
        esc_nome_clean = f"ESCOLA {esc_nome_clean}"

    style_hdr_rep = ParagraphStyle('PEHdrRep', alignment=1, fontSize=10, leading=12, fontName='Times-Bold')
    style_hdr_min = ParagraphStyle('PEHdrMin', alignment=1, fontSize=8.5, leading=10, fontName='Times-Bold')
    style_hdr_gov = ParagraphStyle('PEHdrGov', alignment=1, fontSize=7.5, leading=9, fontName='Times-Roman')
    style_hdr_esc = ParagraphStyle('PEHdrEsc', alignment=1, fontSize=11, leading=13, fontName='Times-Bold', textColor=colors.HexColor('#0f172a'))
    style_pauta_title = ParagraphStyle('PEPautaTitle', alignment=1, fontSize=10.5, leading=12.5, fontName='Times-Bold', textColor=colors.HexColor('#1e3a8a'))
    style_pauta_sub = ParagraphStyle('PEPautaSub', alignment=1, fontSize=8, leading=10, fontName='Times-Roman')

    turma_info = dados_pauta.get('turma', {})
    turma_nome = turma_info.get('nome', 'Turma')
    grau_ano = turma_info.get('grau_ano', '10ª Classe')
    area_nome = turma_info.get('area', '')

    elements.append(Paragraph("REPÚBLICA DE MOÇAMBIQUE", style_hdr_rep))
    elements.append(Paragraph("MINISTÉRIO DA EDUCAÇÃO E CULTURA", style_hdr_min))
    elements.append(Paragraph(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {prov_str.upper()} &nbsp;|&nbsp; SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {dist_str.upper()}", style_hdr_gov))
    elements.append(Paragraph(esc_nome_clean.upper(), style_hdr_esc))
    elements.append(Spacer(1, 0.12 * cm))

    sub_info = f"Classe/Área ou Secção: <b>{grau_ano} {('/ ' + area_nome) if area_nome else ''}</b> &nbsp;&nbsp;|&nbsp;&nbsp; <b>PAUTA DE EXAMES / Ano {ano_letivo}</b> &nbsp;&nbsp;|&nbsp;&nbsp; Turma: <b>{turma_nome}</b>"
    elements.append(Paragraph(sub_info, style_pauta_title))
    elements.append(Spacer(1, 0.25 * cm))

    # Tabela da Pauta
    disciplinas_com_exame = dados_pauta.get('disciplinas_com_exame', [])
    disciplinas_sem_exame = dados_pauta.get('disciplinas_sem_exame', [])
    alunos = dados_pauta.get('alunos', [])

    sh_bold_w = ParagraphStyle('SHBW', fontName='Times-Bold', fontSize=6.5, leading=7.5, alignment=1, textColor=colors.white)
    sh_sub = ParagraphStyle('SHSub', fontName='Times-Bold', fontSize=6, leading=7, alignment=1, textColor=colors.HexColor('#1e293b'))
    st_c = ParagraphStyle('STC', fontName='Times-Roman', fontSize=6.5, leading=7.5, alignment=1)
    st_c_bold = ParagraphStyle('STCB', fontName='Times-Bold', fontSize=6.5, leading=7.5, alignment=1)
    st_red = ParagraphStyle('STR', fontName='Times-Bold', fontSize=6.5, leading=7.5, alignment=1, textColor=colors.HexColor('#dc2626'))
    st_green = ParagraphStyle('STG', fontName='Times-Bold', fontSize=6.5, leading=7.5, alignment=1, textColor=colors.HexColor('#166534'))
    st_nome = ParagraphStyle('STN', fontName='Times-Roman', fontSize=6.5, leading=7.5, alignment=0)

    # Linhas de cabeçalho (3 linhas)
    row_hdr1 = [
        Paragraph("Nº Ordem", sh_bold_w),
        Paragraph("Nº Candidato", sh_bold_w),
        Paragraph("Nome do Aluno", sh_bold_w),
        Paragraph("Gén.", sh_bold_w),
        Paragraph("Turma", sh_bold_w),
    ]
    row_hdr2 = ["", "", "", "", ""]
    row_hdr3 = ["", "", "", "", ""]

    table_styles = [
        ('BACKGROUND', (0, 0), (-1, 0), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('BACKGROUND', (0, 1), (-1, 2), colors.HexColor('#f1f5f9')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('LEFTPADDING', (0, 0), (-1, -1), 1),
        ('RIGHTPADDING', (0, 0), (-1, -1), 1),
        # Merge colunas fixas 0 a 4 através das linhas 0 a 2
        ('SPAN', (0, 0), (0, 2)),
        ('SPAN', (1, 0), (1, 2)),
        ('SPAN', (2, 0), (2, 2)),
        ('SPAN', (3, 0), (3, 2)),
        ('SPAN', (4, 0), (4, 2)),
        ('BACKGROUND', (0, 0), (4, 2), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
    ]

    from apps.pautas.services import colunas_pauta_exames
    colunas_disc = colunas_pauta_exames(dados_pauta)
    curr_col = 5
    for col in colunas_disc:
        d = col['disc']
        if col['inicio_grupo']:
            # 1.º Ciclo (7.ª–9.ª): linha carregada a separar CCS | MCN | AP
            table_styles.append(('LINEBEFORE', (curr_col, 0), (curr_col, -1), 2.2, colors.black))
        d_nome_curto = d['nome'].replace('Língua ', '').replace('Educação ', 'Ed. ')
        if col['com_exame']:
            row_hdr1.extend([Paragraph(d_nome_curto, sh_bold_w), "", "", ""])
            table_styles.append(('SPAN', (curr_col, 0), (curr_col + 3, 0)))

            row_hdr2.extend([
                ParagrafoVertical("Frequência", 'Times-Bold', 5.5, colors.HexColor('#1e293b')),
                ParagrafoVertical("Exame", 'Times-Bold', 5.5, colors.HexColor('#1e293b')),
                ParagrafoVertical("Exame", 'Times-Bold', 5.5, colors.HexColor('#1e293b')),
                ParagrafoVertical("Média", 'Times-Bold', 5.5, colors.HexColor('#1e293b')),
            ])
            row_hdr3.extend([
                Paragraph("", sh_sub),
                Paragraph("1ª", sh_sub),
                Paragraph("2ª", sh_sub),
                Paragraph("", sh_sub),
            ])
            table_styles.append(('SPAN', (curr_col, 1), (curr_col, 2)))
            table_styles.append(('SPAN', (curr_col + 3, 1), (curr_col + 3, 2)))
            curr_col += 4
        else:
            # Coluna única e estreita: o nome da disciplina é escrito na vertical, ocupando as 3 linhas do cabeçalho
            row_hdr1.append(ParagrafoVertical(d_nome_curto, 'Times-Bold', 6.0, colors.white, max_altura=2.9 * cm))
            row_hdr2.append("")
            row_hdr3.append("")
            table_styles.append(('SPAN', (curr_col, 0), (curr_col, 2)))
            table_styles.append(('BACKGROUND', (curr_col, 0), (curr_col, 2), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))))
            curr_col += 1

    # Resultado Final
    row_hdr1.extend([Paragraph("RESULTADO FINAL", sh_bold_w), "", ""])
    table_styles.append(('SPAN', (curr_col, 0), (curr_col + 2, 0)))

    row_hdr2.extend([
        Paragraph("Aprovado(a)", sh_sub),
        Paragraph("MF", sh_sub),
        Paragraph("Secção que Reprovou" if dados_pauta.get('agrupar_por_area') else "Disciplina(s) que Reprovou", sh_sub),
    ])
    row_hdr3.extend(["", "", ""])
    table_styles.append(('SPAN', (curr_col, 1), (curr_col, 2)))
    table_styles.append(('SPAN', (curr_col + 1, 1), (curr_col + 1, 2)))
    table_styles.append(('SPAN', (curr_col + 2, 1), (curr_col + 2, 2)))

    table_data = [row_hdr1, row_hdr2, row_hdr3]

    # Inserir alunos
    for r_idx, aluno in enumerate(alunos, start=3):
        row = [
            Paragraph(str(aluno.get('numero', '')), st_c),
            Paragraph(str(aluno.get('candidato', '')), st_c),
            Paragraph(str(aluno.get('nome', '')), st_nome),
            Paragraph(str(aluno.get('genero', '')), st_c),
            Paragraph(str(aluno.get('turma', '')), st_c),
        ]

        disc_map = aluno.get('disciplinas', {})
        for col in colunas_disc:
            d = col['disc']
            d_data = disc_map.get(d['id']) or {}
            v_freq = d_data.get('frequencia', '-')
            if col['com_exame']:
                v_e1 = d_data.get('exame_1epoca')
                v_e2 = d_data.get('exame_2epoca')
                v_med = d_data.get('media', '-')

                e1_str = f"{v_e1}" if v_e1 is not None and v_e1 != "" else "-"
                e2_str = f"{v_e2}" if v_e2 is not None and v_e2 != "" else "-"
                row.append(Paragraph(str(v_freq), st_c))
                row.append(Paragraph(e1_str, st_c))
                row.append(Paragraph(e2_str, st_c))

                if isinstance(v_med, (int, float)):
                    m_st = st_green if v_med >= limite_positiva() else st_red
                    row.append(Paragraph(str(v_med), m_st))
                else:
                    row.append(Paragraph(str(v_med), st_c_bold))
            else:
                if isinstance(v_freq, (int, float)):
                    f_st = st_green if v_freq >= limite_positiva() else st_red
                    row.append(Paragraph(str(v_freq), f_st))
                else:
                    row.append(Paragraph(str(v_freq), st_c))

        res_info = aluno.get('resultado_final', {})
        res_aprov = str(res_info.get('aprovado', '') or 'Pendente').strip()
        res_mf = res_info.get('mf', '-')
        res_rep = str(res_info.get('disciplinas_reprovou', '---') or '---')

        # 'Aprovado' a preto e 'Reprovado' a vermelho (sem pintar fundo)
        ap_st = ParagraphStyle('ApPreto', fontName='Times-Bold', fontSize=6.5, leading=7.5, textColor=colors.black, alignment=1) if 'Aprovad' in res_aprov else ParagraphStyle('ApVermelho', fontName='Times-Bold', fontSize=6.5, leading=7.5, textColor=colors.HexColor('#dc2626'), alignment=1)
        row.append(Paragraph(res_aprov, ap_st))
        row.append(Paragraph(str(res_mf), st_c_bold))
        row.append(Paragraph(res_rep, ParagraphStyle('SRep', fontName='Times-Roman', fontSize=5.5, leading=6.5, alignment=0)))

        # Zebra striping
        if (r_idx % 2) == 0:
            table_styles.append(('BACKGROUND', (0, r_idx), (-1, r_idx), colors.HexColor('#f8fafc')))

        table_data.append(row)

    # Larguras das colunas
    total_cols = len(row_hdr1)
    w_fixed = [0.8 * cm, 1.3 * cm, 4.0 * cm, 0.6 * cm, 1.1 * cm]
    w_res = [1.5 * cm, 0.7 * cm, 2.5 * cm]
    espaco_discs = 28.5 * cm - sum(w_fixed) - sum(w_res)
    n_cols_discs = (len(disciplinas_com_exame) * 4) + len(disciplinas_sem_exame)
    # Ajuste de largura proporcional e controlado pelo conteúdo: não expandir excessivamente quando há poucas disciplinas
    w_col_disc = min(1.2 * cm, max(0.42 * cm, espaco_discs / max(n_cols_discs, 1)))

    col_widths = list(w_fixed)
    for _ in range(n_cols_discs):
        col_widths.append(w_col_disc)
    col_widths.extend(w_res)

    t = Table(table_data, colWidths=col_widths, repeatRows=3)
    t.setStyle(TableStyle(table_styles))
    elements.append(t)
    elements.append(Spacer(1, 0.4 * cm))

    # Assinaturas
    dap_nome = getattr(escola, 'dap_nome', '') or ''
    dir_nome = getattr(escola, 'director_nome', '') or ''
    dt_nome = turma_info.get('director_turma', '') or ''

    sig_data = [
        ["______________________________", "______________________________", "______________________________"],
        ["O Director de Turma", "O Director Pedagógico (DAP)", "O Director da Escola"],
        [dt_nome, dap_nome, dir_nome]
    ]
    w_sig = (28.5 / 3.0) * cm
    t_sig = Table(sig_data, colWidths=[w_sig, w_sig, w_sig])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(KeepTogether(t_sig))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


# ==================== 2. BOLETIM DE APROVEITAMENTO (VERTICAL / PORTRAIT) ====================

def construir_elementos_boletim(aluno, escola, ano_letivo, notas_disciplinas, orientacao='portrait'):
    styles = getSampleStyleSheet()
    elements = []

    # Logótipo Oficial Escolhido pela Instituição no Topo Centralizado
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=1.3 * cm, height=1.3 * cm))
        elements.append(Spacer(1, 0.1 * cm))
    except Exception:
        pass

    style_country = ParagraphStyle('Country', parent=styles['Normal'], alignment=1, fontSize=11.5, leading=13.5, fontName='Times-Bold')
    style_gov = ParagraphStyle('Gov', parent=styles['Normal'], alignment=1, fontSize=9.5, leading=11.5, fontName='Times-Bold')
    style_sdejt = ParagraphStyle('Sdejt', parent=styles['Normal'], alignment=1, fontSize=8.5, leading=11, fontName='Times-Roman')
    style_school = ParagraphStyle('School', parent=styles['Normal'], alignment=1, fontSize=10.5, leading=13, fontName='Times-Bold')
    style_code = ParagraphStyle('Code', parent=styles['Normal'], alignment=1, fontSize=8.5, leading=10.5, fontName='Times-Roman')

    prov = (_obter_campo_escola(escola, 'provincia', 'Inhambane') or 'Inhambane').upper()
    dist = (_obter_campo_escola(escola, 'distrito', 'Morrumbene') or 'Morrumbene').upper()
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    if not escola_nome.startswith('ESCOLA'):
        escola_nome = f"ESCOLA SECUNDÁRIA DE {escola_nome}"
    codigo_inst = getattr(escola, 'codigo_escola', None) or f"ESC-1001"

    elements.append(Paragraph("REPÚBLICA DE MOÇAMBIQUE", style_country))
    elements.append(Paragraph(f"GOVERNO DA PROVÍNCIA DE {prov}", style_gov))
    elements.append(Paragraph(f"SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {dist}", style_sdejt))
    elements.append(Paragraph(escola_nome, style_school))
    elements.append(Paragraph(f"Código da Instituição: {codigo_inst}", style_code))
    elements.append(Spacer(1, 0.12 * cm))

    # Linha divisória (contida na largura útil de 18.0 cm)
    line_table = Table([[""]], colWidths=[18.0 * cm], rowHeights=[1])
    line_table.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, -1), 1.5, colors.HexColor('#1e3a8a'))]))
    elements.append(line_table)
    elements.append(Spacer(1, 0.18 * cm))

    # Título do Boletim
    style_title = ParagraphStyle('DocTitle', alignment=1, fontSize=11, leading=13.5, fontName='Times-Bold')
    elements.append(Paragraph(f"BOLETIM DE APROVEITAMENTO ESCOLAR — ANO LECTIVO {ano_letivo or 2026}", style_title))
    elements.append(Spacer(1, 2.0 * cm))

    # Caixa de Dados do Aluno
    turma_nome = aluno.turma.nome if (hasattr(aluno, 'turma') and aluno.turma) else '10ª Classe A'
    grau_nome = aluno.turma.grau_ano if (hasattr(aluno, 'turma') and aluno.turma and aluno.turma.grau_ano) else '10ª Classe'
    classe_turma = f"{grau_nome} - {turma_nome}" if grau_nome not in turma_nome else turma_nome
    classe_turma += sufixo_area(aluno)  # Secção/Área de estudo consta no documento
    turno_aluno = getattr(aluno.turma, 'turno', 'Manhã') if (hasattr(aluno, 'turma') and aluno.turma) else 'Manhã'
    if str(turno_aluno).upper() == 'MANHA':
        turno_aluno = 'Manhã'

    style_info = ParagraphStyle('PInfo', fontName='Times-Roman', fontSize=9.5, leading=12)
    info_data = [
        [
            Paragraph(f"<b>Nome do Aluno:</b> {(aluno.nome + ' ' + (getattr(aluno, 'apelido', '') or '')).strip().upper()}", style_info),
            Paragraph(f"<b>Classe / Turma:</b> {classe_turma}", style_info)
        ],
        [
            Paragraph(f"<b>Nº Matrícula:</b> {aluno.matricula}", style_info),
            Paragraph(f"<b>Turno:</b> {turno_aluno}", style_info)
        ]
    ]
    t_info = Table(info_data, colWidths=[10.2 * cm, 7.8 * cm])
    t_info.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.8, colors.HexColor('#777777')),
        ('BACKGROUND', (0, 0), (-1, -1), colors.white),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(t_info)
    elements.append(Spacer(1, 0.25 * cm))

    # Tabela de Avaliações contida em 18.0 cm
    style_th = ParagraphStyle('TH', fontName='Times-Bold', fontSize=9, leading=11.5, alignment=1, textColor=colors.HexColor('#0f172a'))
    style_th_disc = ParagraphStyle('THD', fontName='Times-Bold', fontSize=9.5, leading=12, alignment=0, textColor=colors.HexColor('#0f172a'))
    headers = [
        Paragraph('<b>DISCIPLINA</b>', style_th_disc),
        Paragraph('<b>1º TRIM</b>', style_th),
        Paragraph('<b>2º TRIM</b>', style_th),
        Paragraph('<b>3º TRIM</b>', style_th),
        Paragraph('<b>MÉD. ANUAL</b>', style_th),
        Paragraph('<b>SITUAÇÃO</b>', style_th)
    ]
    tabela_data = [headers]

    style_td_disc = ParagraphStyle('TDisc', fontName='Times-Roman', fontSize=10.5, leading=13, alignment=0)
    style_td_nota = ParagraphStyle('TNota', fontName='Times-Roman', fontSize=10, leading=12.5, alignment=1)
    style_td_med = ParagraphStyle('TMed', fontName='Times-Bold', fontSize=10.5, leading=13, alignment=1)

    from .regras_medias import media_final_trimestral, media_global_completa
    medias_boletim = []

    for item in (notas_disciplinas or []):
        nome_d = item.get('nome') or item.get('disciplina') or 'Disciplina'
        t1 = item.get('t1', item.get('trimestre1', '---'))
        t2 = item.get('t2', item.get('trimestre2', '---'))
        t3 = item.get('t3', item.get('trimestre3', '---'))
        # Boletim: a média final só aparece com as 3 notas trimestrais (1º, 2º e 3º).
        med_val = media_final_trimestral(t1, t2, t3)
        medias_boletim.append(med_val)
        if med_val is None:
            med = '---'
            sit = 'Pendente'
        else:
            med = med_val
            sit = 'Aprovado' if med_val >= limite_positiva() else 'Reprovado'

        sit_color = colors.HexColor('#dc2626') if (sit in ('Reprovado', 'R')) else colors.HexColor('#111827')
        style_sit = ParagraphStyle('Sit', fontName='Times-Bold', fontSize=10, leading=12.5, alignment=1, textColor=sit_color)

        tabela_data.append([
            Paragraph(nome_d, style_td_disc),
            Paragraph(str(t1 if t1 is not None else '---'), style_td_nota),
            Paragraph(str(t2 if t2 is not None else '---'), style_td_nota),
            Paragraph(str(t3 if t3 is not None else '---'), style_td_nota),
            Paragraph(str(med if med is not None else '---'), style_td_med),
            Paragraph(str(sit if sit else '---'), style_sit)
        ])

    # Rodapé da Tabela: MÉDIA GLOBAL só quando todas as disciplinas têm média final
    media_glob_bol = media_global_completa(medias_boletim)
    count_disciplinas = 1 if media_glob_bol is not None else 0
    if media_glob_bol is not None:
        media_global_num = int(round(media_glob_bol + 1e-9))
        sit_global_txt = 'Aprovado' if media_global_num >= limite_positiva() else 'Reprovado'
    else:
        media_global_num = '---'
        sit_global_txt = '---'

    style_foot_lbl = ParagraphStyle('FLbl', fontName='Times-Bold', fontSize=9.5, leading=12, alignment=0)
    style_foot_val = ParagraphStyle('FVal', fontName='Times-Bold', fontSize=10, leading=12, alignment=1)
    style_foot_sit = ParagraphStyle('FSit', fontName='Times-Bold', fontSize=9.5, leading=12, alignment=1, textColor=colors.HexColor('#111827') if sit_global_txt == 'Aprovado' else colors.HexColor('#dc2626'))

    tabela_data.append([
        Paragraph('MÉDIA GLOBAL DO PERÍODO', style_foot_lbl),
        Paragraph('---', style_td_nota),
        Paragraph('---', style_td_nota),
        Paragraph('---', style_td_nota),
        Paragraph(str(media_global_num), style_foot_val),
        Paragraph(sit_global_txt, style_foot_sit)
    ])

    t_notas = Table(tabela_data, colWidths=[6.5 * cm, 2.3 * cm, 2.3 * cm, 2.3 * cm, 2.3 * cm, 2.3 * cm])
    t_notas.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#cbd5e1')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#64748b')),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(t_notas)
    elements.append(Spacer(1, 0.25 * cm))

    # ==================== ELEMENTOS INFERIORES ANCORADOS A 1.0 CM DA MARGEM ====================
    bottom_elements = []

    # Decisão do Conselho
    if count_disciplinas > 0:
        decisao_texto = f"<b>Decisão do Conselho:</b> Resultado pedagógico do aluno: <b>{sit_global_txt}</b> com média global de <b>{media_global_num}</b> valores."
    else:
        decisao_texto = ("<b>Decisão do Conselho:</b> A média final só é apresentada quando o aluno tiver "
                         "as notas do 1º, 2º e 3º trimestres em todas as disciplinas.")

    style_dec = ParagraphStyle('Dec', fontName='Times-Roman', fontSize=9.5, leading=13)
    bottom_elements.append(Paragraph(decisao_texto, style_dec))
    bottom_elements.append(Spacer(1, 0.4 * cm))

    # Assinaturas Oficiais (O Director de Turma | O Director da Escola)
    sig_data = [
        ["__________________________________", "__________________________________"],
        ["O Director de Turma", "O Director da Escola"],
        ["", getattr(escola, 'director_nome', 'A Direcção')]
    ]
    t_sig = Table(sig_data, colWidths=[9.0 * cm, 9.0 * cm])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 9.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    bottom_elements.append(t_sig)

    # Ancoragem dinâmica a 1.0 cm da margem inferior
    elements.append(PushToBottomSpacer(bottom_elements, min_spacing=0.2 * cm))
    for bel in bottom_elements:
        elements.append(bel)

    return elements


@documento('boletim')
def gerar_boletim_pdf(aluno, escola, ano_letivo, notas_disciplinas, orientacao='portrait') -> bytes:
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='portrait')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    elements = construir_elementos_boletim(aluno, escola, ano_letivo, notas_disciplinas, orientacao=orientacao)

    # Compilação com moldura simples e marca d'água
    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 3. DECLARAÇÃO COM NOTAS (VERTICAL / PORTRAIT) ====================

def construir_elementos_declaracao(aluno, escola, ano_letivo, notas_disciplinas, media_global=None, director_nome=None, director_carreira=None, orientacao='portrait'):
    styles = getSampleStyleSheet()
    elements = []

    # Logótipo Oficial Escolhido pela Instituição no Topo Centralizado
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=1.3 * cm, height=1.3 * cm))
        elements.append(Spacer(1, 0.1 * cm))
    except Exception:
        pass

    prov = (_obter_campo_escola(escola, 'provincia', 'Maputo') or 'Maputo').upper()
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    if not escola_nome.startswith('ESCOLA'):
        escola_nome = f"ESCOLA SECUNDÁRIA DE {escola_nome}"
    assinantes = assinantes_da_escola(escola)
    dir_nome = director_nome or assinantes['director_nome']
    dir_carreira = director_carreira or assinantes['director_carreira']

    style_country = ParagraphStyle('Country', parent=styles['Normal'], alignment=1, fontSize=11, leading=13, fontName='Times-Bold')
    style_gov = ParagraphStyle('Gov', parent=styles['Normal'], alignment=1, fontSize=10, leading=12, fontName='Times-Bold')
    style_dpe = ParagraphStyle('Dpe', parent=styles['Normal'], alignment=1, fontSize=9, leading=11, fontName='Times-Roman')
    style_school = ParagraphStyle('School', parent=styles['Normal'], alignment=1, fontSize=10.5, leading=12.5, fontName='Times-Bold')
    style_title = ParagraphStyle('DocTitle', alignment=1, fontSize=13, leading=15.5, fontName='Times-Bold')

    elements.append(Paragraph("REPÚBLICA DE MOÇAMBIQUE", style_country))
    elements.append(Paragraph(f"GOVERNO DA PROVÍNCIA DE {prov}", style_gov))
    elements.append(Paragraph(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO E CULTURA DE {prov}", style_dpe))
    elements.append(Paragraph(escola_nome, style_school))
    elements.append(Spacer(1, 0.12 * cm))
    elements.append(Paragraph("<u>Declaração</u>", style_title))
    elements.append(Spacer(1, 2.0 * cm))

    aluno_nome = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper()
    pai = (getattr(aluno, 'pai', '') or '').strip() or '---'
    mae = (getattr(aluno, 'mae', '') or '').strip() or '---'
    doc_tipo = getattr(aluno, 'tipo_documento', 'Bilhete de Identidade') or 'Bilhete de Identidade'
    doc_num = (getattr(aluno, 'numero_documento', None) or getattr(aluno, 'bi_numero', None) or '').strip() or '---'
    grau_classe = (aluno.turma.grau_ano if (hasattr(aluno, 'turma') and aluno.turma and aluno.turma.grau_ano) else getattr(aluno, 'classe', None)) or '10ª Classe'
    grau_classe += sufixo_area(aluno)  # Secção/Área de estudo consta no documento

    corpo_texto = (
        f"Para os devidos efeitos se declara que <b>{aluno_nome}</b>, filho(a) de <b>{pai}</b> e de <b>{mae}</b>, "
        f"portador(a) do <b>{doc_tipo}</b> número <b>{doc_num}</b>, concluiu com aproveitamento a <b>{grau_classe}</b> "
        f"neste estabelecimento de ensino, no ano lectivo de <b>{ano_letivo or 2026}</b>, com as seguintes classificações:"
    )
    style_body = ParagraphStyle('BodyDecl', parent=styles['Normal'], fontSize=10.5, leading=15, alignment=4, fontName='Times-Roman')
    elements.append(Paragraph(corpo_texto, style_body))
    elements.append(Spacer(1, 0.25 * cm))

    # Tabela com as disciplinas do plano curricular da classe/secção do aluno em 2 Colunas estritamente dentro de 18.0 cm
    notas_map = {}
    lista_disc_nomes = []
    for d in (notas_disciplinas or []):
        n = (d.get('disciplina') or d.get('nome') or '').strip()
        if n and n not in lista_disc_nomes:
            lista_disc_nomes.append(n)
        v = d.get('media_anual') if d.get('media_anual') is not None else (d.get('mediaFinal') if d.get('mediaFinal') is not None else d.get('notaFinal'))
        if n and v not in (None, '-', '---'):
            try:
                notas_map[n] = str(round(float(v)))
            except Exception:
                pass

    if not lista_disc_nomes:
        plano = obter_disciplinas_plano_curricular(aluno, escola)
        lista_disc_nomes = [p.get('nome') for p in plano if p.get('nome')]

    def obter_nota_decl(alvo):
        for ch, vl in notas_map.items():
            if match_disciplina(alvo, ch):
                return vl
        return '---'

    meio_decl = (len(lista_disc_nomes) + 1) // 2
    col_esq = lista_disc_nomes[:meio_decl]
    col_dir = lista_disc_nomes[meio_decl:]

    s_name = ParagraphStyle('SN', fontName='Times-Roman', fontSize=11, leading=13.5)
    s_dots = ParagraphStyle('SD', fontName='Times-Roman', fontSize=10.5, leading=13.5, alignment=1, textColor=colors.HexColor('#666666'))
    s_val = ParagraphStyle('SV', fontName='Times-Bold', fontSize=11, leading=13.5, alignment=2)

    def criar_subitem_2col(disc, w_col=8.7 * cm):
        nota = obter_nota_decl(disc)
        nota_str = f'( {nota} ) valores' if nota != '---' else '( --- )'
        w1 = 5.6 * cm
        w3 = 2.4 * cm
        w2 = w_col - w1 - w3
        t = Table([[
            Paragraph(disc, s_name),
            Paragraph('....', s_dots),
            Paragraph(nota_str, s_val)
        ]], colWidths=[w1, w2, w3])
        t.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 1.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
        ]))
        return t

    rows_2col = []
    for i in range(max(len(col_esq), len(col_dir))):
        d1 = col_esq[i] if i < len(col_esq) else ''
        d2 = col_dir[i] if i < len(col_dir) else ''
        it1 = criar_subitem_2col(d1, 8.7 * cm) if d1 else Paragraph('', s_name)
        it2 = criar_subitem_2col(d2, 8.7 * cm) if d2 else Paragraph('', s_name)
        rows_2col.append([it1, '', it2])

    t_grid = Table(rows_2col, colWidths=[8.8 * cm, 0.4 * cm, 8.8 * cm])
    t_grid.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 1),
        ('RIGHTPADDING', (0, 0), (-1, -1), 1),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(t_grid)
    elements.append(Spacer(1, 0.25 * cm))

    # Média global da Classe: só quando TODAS as disciplinas têm média final.
    from .regras_medias import media_global_completa, media_final_disciplina, nota_numerica
    if notas_disciplinas and media_global_completa(media_final_disciplina(d) for d in notas_disciplinas) is None:
        media_global = None
    med_num = nota_numerica(media_global)
    med_val_str = f"( {int(round(med_num + 1e-9))} ) valores." if med_num is not None else "( --- )"
    style_med = ParagraphStyle('MedDecl', fontName='Times-Bold', fontSize=10.5, leading=13)
    elements.append(Paragraph(f"Média global da Classe: {med_val_str}", style_med))

    # ==================== ELEMENTOS INFERIORES ANCORADOS A 1.0 CM DA MARGEM ====================
    bottom_elements = []

    # Parágrafo do livro do termo de exames
    if med_num is None:
        resultado_str = "Pendente (avaliação incompleta)"
    else:
        resultado_str = "Reprovado" if med_num < limite_positiva() else "Aprovado"
    from apps.notas.termos_servico import referencia_no_livro
    numero_termo, classe_com_exame = referencia_no_livro(escola, aluno, ano_letivo or 2026)
    if classe_com_exame:
        # número real do Livro de Termos; enquanto o termo não for emitido, fica o espaço para preencher à mão
        termo_str = numero_termo or '______'
        abertura = (f"Consta no livro do termo de exames sob o número <b>{termo_str}</b>, folha <b>{termo_str}</b>, "
                    f"do ano lectivo de <b>{ano_letivo or 2026}</b>, que o estudante obteve o resultado de ")
    else:
        abertura = f"No ano lectivo de <b>{ano_letivo or 2026}</b>, o estudante obteve o resultado de "
    fecho_texto = (
        f"{abertura}<b>{resultado_str}</b>.<br/>"
        f"Por ser verdade e me haver sido solicitada, mandei passar a presente declaração que vai por mim assinada "
        f"e autenticada com o carimbo a tinta de óleo em uso nesta instituição."
    )
    bottom_elements.append(Paragraph(fecho_texto, style_body))
    bottom_elements.append(Spacer(1, 0.2 * cm))

    # Datação à direita em Português Oficial
    hoje = formatar_data_extenso_pt()
    bottom_elements.append(Paragraph(f"{prov}, aos {hoje}", ParagraphStyle('PData', fontName='Times-Roman', fontSize=10, alignment=2)))
    bottom_elements.append(Spacer(1, 0.2 * cm))

    # Campos de conferência
    conf_data = [
        [
            Paragraph(f"Extraído por: ____________________________<br/>Data: _____ / _____ / {datetime.date.today().year}", ParagraphStyle('C1', fontName='Times-Roman', fontSize=9, leading=12)),
            Paragraph(f"Conferido por: ____________________________<br/>Data: _____ / _____ / {datetime.date.today().year}", ParagraphStyle('C2', fontName='Times-Roman', fontSize=9, leading=12))
        ]
    ]
    t_conf = Table(conf_data, colWidths=[9.0 * cm, 9.0 * cm])
    t_conf.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    bottom_elements.append(t_conf)
    bottom_elements.append(Spacer(1, 0.2 * cm))

    # Assinatura Centralizada do Diretor da Escola
    sig_data = [
        ["O Director da Escola"],
        ["___________________________________"],
        [dir_nome],
        [f"/{dir_carreira}/" if dir_carreira else ""]
    ]
    t_sig = Table(sig_data, colWidths=[18.0 * cm])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Times-Bold'),
        ('FONTNAME', (0, 2), (-1, 2), 'Times-Bold'),
        ('FONTNAME', (0, 3), (-1, 3), 'Times-Italic'),
        ('FONTSIZE', (0, 0), (-1, -1), 9.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    bottom_elements.append(t_sig)

    # Ancoragem dinâmica a 1.0 cm da margem inferior
    elements.append(PushToBottomSpacer(bottom_elements, min_spacing=0.2 * cm))
    for bel in bottom_elements:
        elements.append(bel)

    return elements


@documento('declaracao')
def gerar_declaracao_pdf(aluno, escola, ano_letivo, notas_disciplinas, media_global=None, director_nome=None, director_carreira=None, orientacao='portrait') -> bytes:
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='portrait')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    elements = construir_elementos_declaracao(
        aluno=aluno,
        escola=escola,
        ano_letivo=ano_letivo,
        notas_disciplinas=notas_disciplinas,
        media_global=media_global,
        director_nome=director_nome,
        director_carreira=director_carreira,
        orientacao=orientacao
    )

    # Compilação com moldura simples e marca d'água
    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 4. CERTIFICADO DE HABILITAÇÕES (VERTICAL / PORTRAIT) ====================

def construir_elementos_certificado(aluno, escola, ano_letivo, notas_disciplinas, media_global=None, codigo_autenticidade=None, orientacao='portrait', **kwargs):
    styles = getSampleStyleSheet()
    elements = []

    # Logótipo Oficial Escolhido pela Instituição no Topo Centralizado
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=1.3 * cm, height=1.3 * cm))
        elements.append(Spacer(1, 0.08 * cm))
    except Exception:
        pass

    prov = _obter_campo_escola(escola, 'provincia', 'Inhambane')
    dist = _obter_campo_escola(escola, 'distrito', 'Massinga')
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    if not escola_nome.startswith('ESCOLA'):
        escola_nome = f"ESCOLA SECUNDÁRIA DE {escola_nome}"
    assinantes = assinantes_da_escola(escola)
    dir_nome = kwargs.get('director_nome') or assinantes['director_nome']
    dir_carreira = kwargs.get('director_carreira') or assinantes['director_carreira']
    chefe_nome = kwargs.get('chefe_secretaria_nome') or assinantes['chefe_nome']
    chefe_carreira = kwargs.get('chefe_secretaria_carreira') or assinantes['chefe_carreira']

    style_country = ParagraphStyle('Country', parent=styles['Normal'], alignment=1, fontSize=11, leading=13, fontName='Times-Bold')
    style_mec = ParagraphStyle('Mec', parent=styles['Normal'], alignment=1, fontSize=10, leading=12, fontName='Times-Bold')
    style_inece = ParagraphStyle('Inece', parent=styles['Normal'], alignment=1, fontSize=8.5, leading=10.5, fontName='Times-Bold')
    style_school = ParagraphStyle('School', parent=styles['Normal'], alignment=1, fontSize=9.5, leading=11.5, fontName='Times-Roman')
    style_title = ParagraphStyle('DocTitle', alignment=1, fontSize=13, leading=15.5, fontName='Times-Bold')

    elements.append(Paragraph("REPÚBLICA DE MOÇAMBIQUE", style_country))
    elements.append(Paragraph("MINISTÉRIO DA EDUCAÇÃO E CULTURA", style_mec))
    elements.append(Paragraph("INSTITUTO NACIONAL DE EXAMES, CERTIFICAÇÃO E EQUIVALÊNCIA", style_inece))
    elements.append(Paragraph(f"<u>a) {escola_nome}</u>", style_school))
    elements.append(Spacer(1, 0.1 * cm))
    elements.append(Paragraph("<u><b>CERTIFICADO DE HABILITAÇÕES</b></u>", style_title))
    elements.append(Spacer(1, 2.0 * cm))

    aluno_nome = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper()
    sexo = 'Feminino' if (getattr(aluno, 'genero', 'M') or '').upper().startswith('F') else 'Masculino'
    nat_dist = getattr(aluno, 'distrito', '') or '______'
    nat_prov = getattr(aluno, 'provincia', '') or '______'
    pai = (getattr(aluno, 'pai', '') or '').strip() or '---'
    mae = (getattr(aluno, 'mae', '') or '').strip() or '---'
    grau_classe = (aluno.turma.grau_ano if (hasattr(aluno, 'turma') and aluno.turma and aluno.turma.grau_ano) else getattr(aluno, 'classe', None)) or '---'
    area = (aluno.turma.area if (hasattr(aluno, 'turma') and aluno.turma and aluno.turma.area) else getattr(aluno, 'area', '')) or '---'

    # Formatação de Data de Nascimento
    dia_nasc = '---'
    mes_nasc = '---'
    ano_nasc = '----'
    if getattr(aluno, 'data_nascimento', None):
        try:
            dn = str(aluno.data_nascimento)
            partes = dn.split('-')
            if len(partes) == 3:
                ano_nasc = partes[0]
                meses_pt = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro']
                mes_idx = int(partes[1]) - 1
                mes_nasc = meses_pt[mes_idx] if 0 <= mes_idx < 12 else partes[1]
                dia_nasc = str(int(partes[2])).zfill(2)
        except Exception:
            pass

    chefe_ident = f"<b>{chefe_nome}</b>" + (f", <i>/{chefe_carreira}/</i>" if chefe_carreira else "") + ", " if chefe_nome else "______________________________, "
    corpo = (
        f"b) {chefe_ident}Chefe da secretaria da <b>{escola_nome}</b>, "
        f"distrito de <b>{dist}</b>, província de <b>{prov}</b>, CERTIFICO em cumprimento do despacho exarado em requerimento "
        f"que fica arquivado nesta secretaria que <b>{aluno_nome}</b>, do Sexo <b>{sexo}</b>, natural de <b>{nat_dist}</b>, "
        f"distrito de <b>{nat_dist}</b>, província de <b>{nat_prov}</b>, nascido no dia <b>{dia_nasc} de {mes_nasc} de {ano_nasc}</b>, "
        f"filho/a de <b>{pai}</b> e de <b>{mae}</b>, concluiu nesta escola como aluno c) <b>Interno</b>, "
        f"em <b>Dezembro de {ano_letivo or 2026}</b>, a <b>{grau_classe}</b> na área de <b>{area}</b>, tendo obtido os seguintes resultados:"
    )
    style_body = ParagraphStyle('BodyCert', parent=styles['Normal'], fontSize=10, leading=14.5, alignment=4, fontName='Times-Roman')
    elements.append(Paragraph(corpo, style_body))
    elements.append(Spacer(1, 0.2 * cm))

    # Tabela de disciplinas do plano curricular da classe/secção do aluno em 2 Colunas equilibradas (18.0 cm total)
    notas_map = {}
    lista_disc_cert = []
    for d in (notas_disciplinas or []):
        nome_d = (d.get('nome') or d.get('disciplina') or '').strip()
        if nome_d and nome_d not in lista_disc_cert:
            lista_disc_cert.append(nome_d)
        v = d.get('media_anual') if d.get('media_anual') is not None else (d.get('mediaFinal') if d.get('mediaFinal') is not None else d.get('notaFinal'))
        if nome_d and v not in (None, '-', '---'):
            try:
                notas_map[nome_d] = str(round(float(v)))
            except Exception:
                pass

    if not lista_disc_cert:
        plano = obter_disciplinas_plano_curricular(aluno, escola)
        lista_disc_cert = [p.get('nome') for p in plano if p.get('nome')]

    def obter_nota_cert(nome):
        for ch, vl in notas_map.items():
            if match_disciplina(nome, ch):
                return vl
        return '---'

    meio_cert = (len(lista_disc_cert) + 1) // 2
    col_esq = lista_disc_cert[:meio_cert]
    col_dir = lista_disc_cert[meio_cert:]

    s_name = ParagraphStyle('SN', fontName='Times-Roman', fontSize=11, leading=13.5)
    s_dots = ParagraphStyle('SD', fontName='Times-Roman', fontSize=10.5, leading=13.5, alignment=1, textColor=colors.HexColor('#666666'))
    s_val = ParagraphStyle('SV', fontName='Times-Bold', fontSize=11, leading=13.5, alignment=2)

    anos_distintos = {(d.get('nome') or d.get('disciplina') or '').strip(): d.get('ano_distinto')
                      for d in (notas_disciplinas or [])}

    def criar_subitem_cert(disc, w_col=8.7 * cm):
        nota = obter_nota_cert(disc)
        rotulo = f'{disc} ({anos_distintos[disc]})' if anos_distintos.get(disc) else disc
        nota_str = f'( {nota} ) valores' if nota != '---' else '( --- )'
        w1 = 5.6 * cm
        w3 = 2.4 * cm
        w2 = w_col - w1 - w3
        t = Table([[
            Paragraph(rotulo, s_name),
            Paragraph('....', s_dots),
            Paragraph(nota_str, s_val)
        ]], colWidths=[w1, w2, w3])
        t.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ]))
        return t

    rows_cert = []
    max_len = max(len(col_esq), len(col_dir))
    for i in range(max_len):
        d1 = col_esq[i] if i < len(col_esq) else ''
        d2 = col_dir[i] if i < len(col_dir) else ''

        it1 = criar_subitem_cert(d1, 8.7 * cm) if d1 else Paragraph('', s_name)
        it2 = criar_subitem_cert(d2, 8.7 * cm) if d2 else Paragraph('', s_name)

        rows_cert.append([it1, '', it2])

    t_grid = Table(rows_cert, colWidths=[8.8 * cm, 0.4 * cm, 8.8 * cm])
    t_grid.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 1),
        ('RIGHTPADDING', (0, 0), (-1, -1), 1),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(t_grid)
    elements.append(Spacer(1, 0.2 * cm))

    # Média Global (Destacada e Centralizada)
    if media_global is not None and str(media_global) not in ('-', '---'):
        try:
            med_int = round(float(media_global))
            texto_med = f'<font color="#b91c1c"><b>Média Global: ( {med_int} ) Valores</b></font>'
        except Exception:
            texto_med = '<b>Média Global: ( --- ) Valores</b>'
    else:
        texto_med = '<b>Média Global: ( --- ) Valores</b>'

    style_med = ParagraphStyle('MedGlobal', parent=styles['Normal'], fontSize=11, leading=14, fontName='Times-Bold', alignment=1)
    elements.append(Paragraph(texto_med, style_med))

    # ==================== ELEMENTOS INFERIORES ANCORADOS A 1.0 CM DA MARGEM ====================
    bottom_elements = []

    # Texto de Encerramento Oficial
    pauta_num = kwargs.get('pauta_num') or '______'
    from apps.notas.termos_servico import referencia_no_livro
    termo_num = referencia_no_livro(escola, aluno, ano_letivo or 2026)[0] or '______'
    matricula = getattr(aluno, 'matricula', 'MAT-2026-1006')

    fecho = (
        f"Os resultados constam da pauta nº <b>{pauta_num}</b> e do livro de Termo de Exames nº <b>{termo_num}</b>, código do aluno <b>{matricula}</b>.<br/>"
        f"E, por ser verdade passo o presente certificado que assino e autentico a tinta de óleo/selo branco em uso neste Estabelecimento de Ensino."
    )
    bottom_elements.append(Paragraph(fecho, style_body))
    bottom_elements.append(Spacer(1, 0.18 * cm))

    # Datação em Português
    hoje = formatar_data_extenso_pt()
    bottom_elements.append(Paragraph(f"{dist}, aos {hoje}", ParagraphStyle('PCertData', fontName='Times-Roman', fontSize=9.5, alignment=1)))
    bottom_elements.append(Spacer(1, 0.22 * cm))

    # QR Code e Autenticidade Digital
    cod = codigo_autenticidade or f"CERT-MZ-5001234567-{matricula}-{ano_letivo or 2026}"
    domain_base = os.environ.get('SIGE_PUBLIC_URL', 'https://sigeima.duckdns.org').rstrip('/')
    qr_url = f"{domain_base}/verificar-certificado.html?codigo={cod}"
    qr_img = gerar_qr_code_image(qr_url)
    rl_qr = RLImage(qr_img, width=1.5 * cm, height=1.5 * cm)

    # Assinaturas Oficiais (3 Colunas estritamente em 18.0 cm)
    col_esq_content = [
        Paragraph("Extrai: _______&nbsp;&nbsp;&nbsp;Conferi: _______", ParagraphStyle('AExtrai', fontName='Times-Roman', fontSize=8, leading=10.5)),
        Spacer(1, 0.12 * cm),
        Paragraph("<b>O Chefe da Secretaria</b>", ParagraphStyle('AChefe', fontName='Times-Bold', fontSize=9, leading=11, alignment=1)),
        Paragraph("_____________________________", ParagraphStyle('ALinha1', fontName='Times-Roman', fontSize=9, alignment=1)),
        Paragraph(f"<b>{chefe_nome}</b>" if chefe_nome else "&nbsp;", ParagraphStyle('AChefeN', fontName='Times-Bold', fontSize=8.5, leading=11, alignment=1)),
        Paragraph(f"<i>/{chefe_carreira}/</i>" if chefe_carreira else "&nbsp;", ParagraphStyle('AChefeC', fontName='Times-Italic', fontSize=8, leading=10, alignment=1)),
    ]

    col_meio_content = [
        rl_qr,
        Spacer(1, 0.05 * cm),
        Paragraph(f"<font size=6.5 color='#333333'>{cod}</font>", ParagraphStyle('AQrCod', fontName='Times-Roman', fontSize=6.5, leading=8, alignment=1))
    ]

    col_dir_content = [
        Paragraph("&nbsp;", ParagraphStyle('ASpace', fontSize=8, leading=10.5)),
        Spacer(1, 0.12 * cm),
        Paragraph("<b>O Director da Escola</b>", ParagraphStyle('ADir', fontName='Times-Bold', fontSize=9, leading=11, alignment=1)),
        Paragraph("_____________________________", ParagraphStyle('ALinha2', fontName='Times-Roman', fontSize=9, alignment=1)),
        Paragraph(f"<b>{dir_nome}</b>" if dir_nome else "&nbsp;", ParagraphStyle('ADirN', fontName='Times-Bold', fontSize=8.5, leading=11, alignment=1)),
        Paragraph(f"<i>/{dir_carreira}/</i>" if dir_carreira else "&nbsp;", ParagraphStyle('ADirC', fontName='Times-Italic', fontSize=8, leading=10, alignment=1)),
    ]

    t_sigs = Table([[col_esq_content, col_meio_content, col_dir_content]], colWidths=[6.5 * cm, 5.0 * cm, 6.5 * cm])
    t_sigs.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))
    bottom_elements.append(t_sigs)

    # Ancoragem dinâmica a 1.0 cm da margem inferior
    elements.append(PushToBottomSpacer(bottom_elements, min_spacing=0.2 * cm))
    for bel in bottom_elements:
        elements.append(bel)

    return elements


@documento('certificado')
def gerar_certificado_pdf(aluno, escola, ano_letivo, notas_disciplinas, media_global=None, codigo_autenticidade=None, orientacao='portrait', **kwargs) -> bytes:
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='portrait')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    elements = construir_elementos_certificado(
        aluno=aluno,
        escola=escola,
        ano_letivo=ano_letivo,
        notas_disciplinas=notas_disciplinas,
        media_global=media_global,
        codigo_autenticidade=codigo_autenticidade,
        orientacao=orientacao,
        **kwargs
    )

    # Compilação com moldura dupla ornamental e marca d'água
    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'dupla', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'dupla', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 5. ACTA DO CONSELHO (HORIZONTAL / LANDSCAPE) ====================

class ParagrafoCompacto(Flowable):
    """
    Texto de células de tabelas estatísticas densas (acta). A padronização global força 12 pt em
    todos os Paragraph; este flowable mantém o tamanho pedido e escapa a essa padronização.
    """
    def __init__(self, texto, font='Times-Roman', size=5.5, leading=None, align=1, color=colors.black):
        super().__init__()
        st = ParagraphStyle('compacto')
        st.fontName = font
        st.fontSize = size
        st.leading = leading or (size + 1.2)
        st.alignment = align
        st.textColor = color
        self._p = _ReportLabParagraph(texto, st)

    def wrap(self, availWidth, availHeight):
        self.width, self.height = self._p.wrap(availWidth, availHeight)
        return self.width, self.height

    def draw(self):
        self._p.drawOn(self.canv, 0, 0)


@documento('acta')
def gerar_acta_pdf(turma, escola, periodo, ano_letivo, dados_alunos,
                    tabela_efectivo=None, tabela_aproveitamento=None,
                    disciplinas=None, trimestres_com_notas=None,
                    estatisticas=None, presidente=None, data_sessao=None,
                    orientacao='landscape', params_sessao=None, **kwargs) -> bytes:
    # Tabelas densas da acta usam o TableStyle original (a padronização global forçaria 12 pt e sobrepunha linhas de 8,5 pt)
    TableStyle = _ReportLabTableStyle
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='landscape')
    largura_util = page_size[0] - 2.0 * cm
    retrato = page_size[0] < page_size[1]
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.0 * cm,
        leftMargin=1.0 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    styles = getSampleStyleSheet()
    elements = []

    # 1. Logótipo Oficial Escolhido pela Instituição no Cabeçalho
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    try:
        elements.append(RLImage(io.BytesIO(logo_bytes), width=0.9 * cm, height=0.9 * cm))
        elements.append(Spacer(1, 0.08 * cm))
    except Exception:
        pass

    prov_str = (getattr(escola, 'provincia', '') or 'Inhambane').upper()
    dist_str = (getattr(escola, 'distrito', '') or 'Massinga').upper()
    esc_nome = (getattr(escola, 'nome', '') or 'Escola Secundária').upper()

    style_rep = ParagraphStyle('ActaHdrRep', alignment=1, fontSize=9.5, leading=11, fontName='Times-Bold')
    style_min = ParagraphStyle('ActaHdrMin', alignment=1, fontSize=9.0, leading=10.5, fontName='Times-Bold')
    style_gov = ParagraphStyle('ActaHdrGov', alignment=1, fontSize=8.0, leading=9.5, fontName='Times-Roman')
    style_esc = ParagraphStyle('ActaHdrEsc', alignment=1, fontSize=9.5, leading=11, fontName='Times-Bold')

    elements.append(Paragraph("REPÚBLICA DE MOÇAMBIQUE", style_rep))
    elements.append(Paragraph("MINISTÉRIO DA EDUCAÇÃO E CULTURA", style_min))
    elements.append(Paragraph(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {prov_str} | SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {dist_str}", style_gov))
    elements.append(Paragraph(esc_nome, style_esc))
    elements.append(Spacer(1, 0.1 * cm))

    # 2. Título da Acta e Subtítulo Oficial
    style_title = ParagraphStyle('ActaTitle', parent=styles['Normal'], alignment=1, fontSize=10.0, leading=12, fontName='Times-Bold')
    style_sub = ParagraphStyle('ActaSub', parent=styles['Normal'], alignment=1, fontSize=8.0, leading=9.5, fontName='Times-Bold', textColor=colors.HexColor('#1e3a8a'))
    elements.append(Paragraph(f"ACTA DO CONSELHO DE AVALIAÇÃO DA TURMA {turma.nome} — {ano_letivo or 2026}", style_title))
    elements.append(Paragraph(f"SECTOR PEDAGÓGICO — {turma.grau_ano} | CURSO {'NOCTURNO' if (turma.turno or '').upper() == 'NOITE' else 'DIURNO'}", style_sub))
    elements.append(Spacer(1, 0.1 * cm))

    # 3. Extrair dados da Sessão e Montar Texto Protocolar Oficial
    ps = dict(params_sessao or {})
    p1 = ps.get('presidenteT1') or presidente or '____________________'
    p2 = ps.get('presidenteT2') or presidente or '____________________'
    p3 = ps.get('presidenteT3') or presidente or '____________________'

    def _formatar_data_br(val):
        if not val:
            return f"___/___/{ano_letivo or 2026}"
        val = str(val).strip()
        if re.match(r'^\d{4}-\d{2}-\d{2}$', val):
            parts = val.split('-')
            return f"{parts[2]}/{parts[1]}/{parts[0]}"
        return val

    dt1 = _formatar_data_br(ps.get('dataT1') or data_sessao)
    dt2 = _formatar_data_br(ps.get('dataT2') or data_sessao)
    dt3 = _formatar_data_br(ps.get('dataT3') or data_sessao)

    hIni1 = ps.get('horaInicioT1') or '____'
    mIni1 = ps.get('minInicioT1') or '____'
    hFim1 = ps.get('horaFimT1') or '____'
    mFim1 = ps.get('minFimT1') or '____'

    hIni2 = ps.get('horaInicioT2') or '____'
    mIni2 = ps.get('minInicioT2') or '____'
    hFim2 = ps.get('horaFimT2') or '____'
    mFim2 = ps.get('minFimT2') or '____'

    hIni3 = ps.get('horaInicioT3') or '____'
    mIni3 = ps.get('minInicioT3') or '____'
    hFim3 = ps.get('horaFimT3') or '____'
    mFim3 = ps.get('minFimT3') or '____'

    dt_turma = ps.get('directorTurma') or (turma.director_turma.nome if getattr(turma, 'director_turma', None) else '____________________')
    curso_txt = 'Nocturno' if (turma.turno or '').upper() == 'NOITE' else 'Diurno'

    texto_protocolar = (
        f"Sob presidência do senhor professor <b>{p1}</b> (Iº Trimestre); <b>{p2}</b> (IIº Trimestre); <b>{p3}</b> (IIIº Trimestre); "
        f"director/substituto do director de turma <b>{dt_turma}</b> da turma <b>{turma.nome}</b> do grupo da <b>{turma.grau_ano}</b>, "
        f"curso <b>{curso_txt}</b>, realizou-se o Conselho de Avaliação do Iº; IIº, IIIº, Trimestre no dia <b>{dt1}</b>; <b>{dt2}</b>; <b>{dt3}</b>, "
        f"com início às <b>{hIni1}</b> horas e <b>{mIni1}</b> minutos e com término às <b>{hFim1}</b> horas e <b>{mFim1}</b> minutos (Iº Trim); "
        f"<b>{hIni2}</b> horas e <b>{mIni2}</b> minutos e com término às <b>{hFim2}</b> horas e <b>{mFim2}</b> minutos (IIº Trim); "
        f"<b>{hIni3}</b> horas e <b>{mIni3}</b> minutos e com término às <b>{hFim3}</b> horas e <b>{mFim3}</b> minutos (IIIº Trim). "
        f"No final deste conselho colheram-se os resultados que abaixo vão discriminados de todos os membros que participaram:"
    )
    style_proto = ParagraphStyle('ActaProto', parent=styles['Normal'], alignment=4, fontSize=7.4, leading=9.2, fontName='Times-Roman')
    elements.append(Paragraph(texto_protocolar, style_proto))
    elements.append(Spacer(1, 0.12 * cm))

    # Obter ou calcular as tabelas se não foram passadas
    te = tabela_efectivo or {}
    ta = tabela_aproveitamento or {}
    tc = trimestres_com_notas or {'t1': True, 't2': False, 't3': False, 'fimAno': False}
    discs = disciplinas or []

    if not te or not ta:
        try:
            from apps.pautas.views import _calcular_tabelas_acta
            te, ta, discs, tc = _calcular_tabelas_acta(dados_alunos, discs)
        except Exception:
            pass

    # 4. TABELA 1: Aproveitamento por Trimestres e Fim do Ano (Efectivos e Movimento por Género)
    hdr_t1_rows = [
        ['CATEGORIA', 'GÉN', 'Iº TRIMESTRE', '', 'IIº TRIMESTRE', '', 'IIIº TRIMESTRE', '', 'FIM DO ANO', ''],
        ['', '', 'Nº', '%', 'Nº', '%', 'Nº', '%', 'Nº', '%']
    ]
    data_t1 = list(hdr_t1_rows)
    cats_te = [
        ('Matrículas / Efectivo Inicial', 'inscritos'),
        ('Desistentes', 'desistentes'),
        ('Transferidos', 'transferidos'),
        ('Falecidos', 'falecidos'),
        ('Perdeu Ano por Faltas', 'perdeuFaltas'),
        ('Anulou Matrícula', 'anulouMatricula'),
        ('Alunos Avaliados', 'avaliados'),
    ]

    t1_styles = [
        ('BACKGROUND', (0, 0), (-1, 1), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('TEXTCOLOR', (0, 0), (-1, 1), colors.white),
        ('FONTNAME', (0, 0), (-1, 1), 'Times-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('LEADING', (0, 0), (-1, -1), 6.5),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('TOPPADDING', (0, 0), (-1, -1), 0.6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0.6),
        ('LEFTPADDING', (0, 0), (-1, -1), 1),
        ('RIGHTPADDING', (0, 0), (-1, -1), 1),
        ('SPAN', (0, 0), (0, 1)),
        ('SPAN', (1, 0), (1, 1)),
        ('SPAN', (2, 0), (3, 0)),
        ('SPAN', (4, 0), (5, 0)),
        ('SPAN', (6, 0), (7, 0)),
        ('SPAN', (8, 0), (9, 0)),
    ]

    curr_row_t1 = 2
    for label, chave in cats_te:
        t1_styles.append(('SPAN', (0, curr_row_t1), (0, curr_row_t1 + 2)))
        t1_styles.append(('ALIGN', (0, curr_row_t1), (0, curr_row_t1 + 2), 'LEFT'))
        t1_styles.append(('LEFTPADDING', (0, curr_row_t1), (0, curr_row_t1 + 2), 2))
        is_inicial = (chave == 'inscritos')

        for gen in ['H', 'M', 'HM']:
            prop = 'h' if gen == 'H' else ('m' if gen == 'M' else 'hm')
            pct_prop = 'pctH' if gen == 'H' else ('pctM' if gen == 'M' else 'pct')

            tem_t1 = tc.get('t1') or is_inicial
            v_t1 = str(te.get('t1', {}).get(chave, {}).get(prop, '-')) if (tem_t1 and te.get('t1', {}).get(chave)) else ('-' if not is_inicial else str(te.get('t1', {}).get('inscritos', {}).get(prop, '-')))
            p_t1 = f"{te.get('t1', {}).get(chave, {}).get(pct_prop, 100 if is_inicial else 0)}%" if (tem_t1 and te.get('t1', {}).get(chave)) else ('100%' if is_inicial and v_t1 != '-' else '-')

            tem_t2 = tc.get('t2') or is_inicial
            v_t2 = str(te.get('t2', {}).get(chave, {}).get(prop, v_t1 if is_inicial else '-')) if (tem_t2 and (te.get('t2', {}).get(chave) or is_inicial)) else '-'
            p_t2 = f"{te.get('t2', {}).get(chave, {}).get(pct_prop, 100 if is_inicial else 0)}%" if (tem_t2 and (te.get('t2', {}).get(chave) or is_inicial)) else ('100%' if is_inicial and v_t2 != '-' else '-')

            tem_t3 = tc.get('t3') or is_inicial
            v_t3 = str(te.get('t3', {}).get(chave, {}).get(prop, v_t1 if is_inicial else '-')) if (tem_t3 and (te.get('t3', {}).get(chave) or is_inicial)) else '-'
            p_t3 = f"{te.get('t3', {}).get(chave, {}).get(pct_prop, 100 if is_inicial else 0)}%" if (tem_t3 and (te.get('t3', {}).get(chave) or is_inicial)) else ('100%' if is_inicial and v_t3 != '-' else '-')

            tem_fa = tc.get('fimAno') or is_inicial
            v_fa = str(te.get('fimAno', {}).get(chave, {}).get(prop, v_t1 if is_inicial else '-')) if (tem_fa and (te.get('fimAno', {}).get(chave) or is_inicial)) else '-'
            p_fa = f"{te.get('fimAno', {}).get(chave, {}).get(pct_prop, 100 if is_inicial else 0)}%" if (tem_fa and (te.get('fimAno', {}).get(chave) or is_inicial)) else ('100%' if is_inicial and v_fa != '-' else '-')

            if gen == 'HM':
                t1_styles.append(('BACKGROUND', (1, curr_row_t1), (-1, curr_row_t1), colors.HexColor('#f1f5f9')))
                t1_styles.append(('FONTNAME', (1, curr_row_t1), (-1, curr_row_t1), 'Times-Bold'))

            data_t1.append([label if gen == 'H' else '', gen, v_t1, p_t1, v_t2, p_t2, v_t3, p_t3, v_fa, p_fa])
            curr_row_t1 += 1

    t1_col_widths = [3.2 * cm, 0.65 * cm, 1.2 * cm, 1.1 * cm, 1.2 * cm, 1.1 * cm, 1.2 * cm, 1.1 * cm, 1.2 * cm, 1.1 * cm]
    for _c in (1, 3, 5, 7):
        t1_styles.append(('LINEAFTER', (_c, 0), (_c, -1), 1.3, colors.HexColor('#1e3a8a')))
    for _r in range(2, len(data_t1), 3):
        t1_styles.append(('LINEBELOW', (0, _r + 2), (-1, _r + 2), 1.3, colors.HexColor('#1e3a8a')))
    t1_styles.append(('BOX', (0, 0), (-1, -1), 1.4, colors.HexColor('#1e3a8a')))
    t1_table = Table(data_t1, colWidths=t1_col_widths, rowHeights=[12, 11] + [10] * 21)
    t1_table.setStyle(TableStyle(t1_styles))

    # 5. TABELA 2: Aproveitamento Pedagógico por Faixas e Crescimento
    hdr_t2_rows = [
        ['CLASSIFICAÇÃO', 'GÉN', 'Iº TRIMESTRE', '', 'IIº TRIMESTRE', '', 'IIIº TRIMESTRE', '', 'FIM DO ANO', '', 'CRESCIMENTO', '', ''],
        ['', '', 'Nº', '%', 'Nº', '%', 'Nº', '%', 'Nº', '%', 'I-II', 'II-III', 'GLO']
    ]
    data_t2 = list(hdr_t2_rows)
    cats_ta = [
        ('Alunos Avaliados', 'avaliados', False),
        ('Não Satisfatório (0-9,4)', 'naoSatisfatorio', False),
        ('Satisfatório (9,5-13,4)', 'satisfatorio', False),
        ('Bom (13,5-16,4)', 'bom', False),
        ('Muito Bom (16,5-18,4)', 'muitoBom', False),
        ('Excelente (18,5-20)', 'excelente', False),
        ('TOTAL APROVADOS', 'aprovados', True),
        ('TOTAL REPROVADOS', 'reprovados', False),
    ]

    t2_styles = [
        ('BACKGROUND', (0, 0), (-1, 1), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('TEXTCOLOR', (0, 0), (-1, 1), colors.white),
        ('FONTNAME', (0, 0), (-1, 1), 'Times-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('LEADING', (0, 0), (-1, -1), 6.5),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('TOPPADDING', (0, 0), (-1, -1), 0.6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0.6),
        ('LEFTPADDING', (0, 0), (-1, -1), 1),
        ('RIGHTPADDING', (0, 0), (-1, -1), 1),
        ('SPAN', (0, 0), (0, 1)),
        ('SPAN', (1, 0), (1, 1)),
        ('SPAN', (2, 0), (3, 0)),
        ('SPAN', (4, 0), (5, 0)),
        ('SPAN', (6, 0), (7, 0)),
        ('SPAN', (8, 0), (9, 0)),
        ('SPAN', (10, 0), (12, 0)),
    ]

    curr_row_t2 = 2
    for label, chave, is_aprov in cats_ta:
        t2_styles.append(('SPAN', (0, curr_row_t2), (0, curr_row_t2 + 2)))
        t2_styles.append(('ALIGN', (0, curr_row_t2), (0, curr_row_t2 + 2), 'LEFT'))
        t2_styles.append(('LEFTPADDING', (0, curr_row_t2), (0, curr_row_t2 + 2), 2))

        for gen in ['H', 'M', 'HM']:
            prop = 'h' if gen == 'H' else ('m' if gen == 'M' else 'hm')
            pct_prop = 'pctH' if gen == 'H' else ('pctM' if gen == 'M' else 'pct')

            tem_notas_t1 = tc.get('t1') and (ta.get('t1', {}).get('avaliados', {}).get('hm', 0) > 0)
            v_t1 = str(ta.get('t1', {}).get(chave, {}).get(prop, '-')) if (tem_notas_t1 and ta.get('t1', {}).get(chave)) else '-'
            p_t1 = f"{ta.get('t1', {}).get(chave, {}).get(pct_prop, 100 if chave == 'avaliados' else 0)}%" if (tem_notas_t1 and ta.get('t1', {}).get(chave)) else '-'

            tem_notas_t2 = tc.get('t2') and (ta.get('t2', {}).get('avaliados', {}).get('hm', 0) > 0)
            v_t2 = str(ta.get('t2', {}).get(chave, {}).get(prop, '-')) if (tem_notas_t2 and ta.get('t2', {}).get(chave)) else '-'
            p_t2 = f"{ta.get('t2', {}).get(chave, {}).get(pct_prop, 100 if chave == 'avaliados' else 0)}%" if (tem_notas_t2 and ta.get('t2', {}).get(chave)) else '-'

            tem_notas_t3 = tc.get('t3') and (ta.get('t3', {}).get('avaliados', {}).get('hm', 0) > 0)
            v_t3 = str(ta.get('t3', {}).get(chave, {}).get(prop, '-')) if (tem_notas_t3 and ta.get('t3', {}).get(chave)) else '-'
            p_t3 = f"{ta.get('t3', {}).get(chave, {}).get(pct_prop, 100 if chave == 'avaliados' else 0)}%" if (tem_notas_t3 and ta.get('t3', {}).get(chave)) else '-'

            tem_notas_fa = tc.get('fimAno') and (ta.get('fimAno', {}).get('avaliados', {}).get('hm', 0) > 0)
            v_fa = str(ta.get('fimAno', {}).get(chave, {}).get(prop, '-')) if (tem_notas_fa and ta.get('fimAno', {}).get(chave)) else '-'
            p_fa = f"{ta.get('fimAno', {}).get(chave, {}).get(pct_prop, 100 if chave == 'avaliados' else 0)}%" if (tem_notas_fa and ta.get('fimAno', {}).get(chave)) else '-'

            c1_2 = '-'
            if tem_notas_t1 and tem_notas_t2:
                n1 = float(ta.get('t1', {}).get(chave, {}).get(pct_prop, 0))
                n2 = float(ta.get('t2', {}).get(chave, {}).get(pct_prop, 0))
                dif = round(n2 - n1, 1)
                c1_2 = f"+{dif}%" if dif > 0 else f"{dif}%"

            c2_3 = '-'
            if tem_notas_t2 and tem_notas_t3:
                n2 = float(ta.get('t2', {}).get(chave, {}).get(pct_prop, 0))
                n3 = float(ta.get('t3', {}).get(chave, {}).get(pct_prop, 0))
                dif = round(n3 - n2, 1)
                c2_3 = f"+{dif}%" if dif > 0 else f"{dif}%"

            c_glo = '-'
            if tem_notas_t1 and tem_notas_fa:
                n1 = float(ta.get('t1', {}).get(chave, {}).get(pct_prop, 0))
                nfa = float(ta.get('fimAno', {}).get(chave, {}).get(pct_prop, 0))
                dif = round(nfa - n1, 1)
                c_glo = f"+{dif}%" if dif > 0 else f"{dif}%"

            if is_aprov:
                t2_styles.append(('BACKGROUND', (0, curr_row_t2), (-1, curr_row_t2), colors.HexColor('#dcfce7')))
                t2_styles.append(('TEXTCOLOR', (0, curr_row_t2), (-1, curr_row_t2), colors.HexColor('#166534')))
                t2_styles.append(('FONTNAME', (0, curr_row_t2), (-1, curr_row_t2), 'Times-Bold'))
            elif gen == 'HM':
                t2_styles.append(('BACKGROUND', (1, curr_row_t2), (-1, curr_row_t2), colors.HexColor('#f1f5f9')))
                t2_styles.append(('FONTNAME', (1, curr_row_t2), (-1, curr_row_t2), 'Times-Bold'))

            data_t2.append([label if gen == 'H' else '', gen, v_t1, p_t1, v_t2, p_t2, v_t3, p_t3, v_fa, p_fa, c1_2, c2_3, c_glo])
            curr_row_t2 += 1

    t2_col_widths = [2.8 * cm, 0.6 * cm, 0.95 * cm, 0.95 * cm, 0.95 * cm, 0.95 * cm, 0.95 * cm, 0.95 * cm, 0.95 * cm, 0.95 * cm, 1.0 * cm, 1.0 * cm, 1.0 * cm]
    for _c in (1, 3, 5, 7, 9):
        t2_styles.append(('LINEAFTER', (_c, 0), (_c, -1), 1.3, colors.HexColor('#1e3a8a')))
    for _r in range(2, len(data_t2), 3):
        t2_styles.append(('LINEBELOW', (0, _r + 2), (-1, _r + 2), 1.3, colors.HexColor('#1e3a8a')))
    t2_styles.append(('BOX', (0, 0), (-1, -1), 1.4, colors.HexColor('#1e3a8a')))
    t2_table = Table(data_t2, colWidths=t2_col_widths, rowHeights=[12, 11] + [10] * 24)
    t2_table.setStyle(TableStyle(t2_styles))

    # Título das tabelas lado a lado e inclusão imediata na Página 1 após a informação
    style_th_block = ParagraphStyle('THB', fontName='Times-Bold', fontSize=8, leading=10, alignment=1, textColor=colors.HexColor('#1e3a8a'))
    col_t1 = [Paragraph("<b>APROVEITAMENTO POR TRIMESTRES E FIM DO ANO (EFECTIVOS E MOVIMENTO)</b>", style_th_block), Spacer(1, 0.06 * cm), t1_table]
    col_t2 = [Paragraph("<b>APROVEITAMENTO PEDAGÓGICO POR FAIXAS E CRESCIMENTO</b>", style_th_block), Spacer(1, 0.06 * cm), t2_table]

    if retrato:
        # Em vertical não cabem lado a lado: empilhadas, cada uma inteira na sua página
        elements.extend(col_t1)
        elements.append(Spacer(1, 0.15 * cm))
        elements.extend(col_t2)
    else:
        t_side_by_side = Table([[col_t1, col_t2]], colWidths=[13.2 * cm, 14.3 * cm])
        t_side_by_side.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements.append(t_side_by_side)

    # 6. TABELA 3: Aproveitamento Pedagógico por Disciplina (Fluxo Contínuo)
    if discs:
        elements.append(Spacer(1, 0.2 * cm))
        style_sec =ParagraphStyle('SecHdr', fontName='Times-Bold', fontSize=9.5, leading=12, alignment=1, textColor=colors.HexColor('#1e3a8a'))
        elements.append(Paragraph("<b>ÁREA CURRICULAR & ESTATÍSTICA PEDAGÓGICA POR DISCIPLINA</b>", style_sec))
        elements.append(Spacer(1, 0.2 * cm))

        num_d = len(discs)
        col_w_class = 3.5 * cm
        disp_w = largura_util - col_w_class - 0.2 * cm
        d_width = disp_w / max(num_d, 1)
        sub_w = d_width / 3.0

        t3_widths = [col_w_class] + [sub_w] * (num_d * 3)

        row0 = ['CLASSIFICAÇÃO']
        row1 = ['']
        for d in discs:
            row0.extend([ParagrafoCompacto((d.get('nome', '') or '').upper(), 'Times-Bold', 5.5, 6.5, 1, colors.white), '', ''])
            row1.extend(['H', 'M', 'HM'])

        data_t3 = [row0, row1]

        faixas_disc = [
            ('[0 - 9,4 valores]', 'faixa0_9', False),
            ('[9,5 - 13,4 valores]', 'faixa10_13', False),
            ('[13,5 - 16,4 valores]', 'faixa14_16', False),
            ('[16,5 - 18,4 valores]', 'faixa17_18', False),
            ('[18,5 - 20 valores]', 'faixa19_20', False),
            ('Alunos Avaliados', 'avaliados', 'neutral'),
            ('Notas Positivas', 'positivas', 'success'),
            ('% Positivas', 'positivas_pct', 'success'),
            ('Assinatura do Docente', 'assinatura', 'docente'),
        ]

        t3_styles = [
            ('BACKGROUND', (0, 0), (-1, 1), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
            ('TEXTCOLOR', (0, 0), (-1, 1), colors.white),
            ('FONTNAME', (0, 0), (-1, 1), 'Times-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('LEADING', (0, 0), (-1, -1), 6.5),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
            ('TOPPADDING', (0, 0), (-1, -1), 2.2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.2),
            ('LEFTPADDING', (0, 0), (-1, -1), 1),
            ('RIGHTPADDING', (0, 0), (-1, -1), 1),
            ('SPAN', (0, 0), (0, 1)),
            ('ALIGN', (0, 2), (0, -1), 'LEFT'),
            ('LEFTPADDING', (0, 2), (0, -1), 3),
        ]

        for i in range(num_d):
            c_start = 1 + i * 3
            t3_styles.append(('SPAN', (c_start, 0), (c_start + 2, 0)))

        for f_label, f_key, f_type in faixas_disc:
            r = [f_label]
            for d in discs:
                if f_type == 'docente':
                    r.extend(['_________________', '', ''])
                elif f_key == 'positivas_pct':
                    pos_h = d.get('positivas', {}).get('pctH', 0)
                    pos_m = d.get('positivas', {}).get('pctM', 0)
                    pos_hm = d.get('positivas', {}).get('pct', 0)
                    r.extend([f"{pos_h}%", f"{pos_m}%", f"{pos_hm}%"])
                else:
                    bloco = d.get(f_key, {})
                    r.extend([str(bloco.get('h', 0)), str(bloco.get('m', 0)), str(bloco.get('hm', 0))])
            data_t3.append(r)

        r_idx = 2
        for _, _, f_type in faixas_disc:
            if f_type == 'neutral':
                t3_styles.append(('BACKGROUND', (0, r_idx), (-1, r_idx), colors.HexColor('#f1f5f9')))
                t3_styles.append(('FONTNAME', (0, r_idx), (-1, r_idx), 'Times-Bold'))
            elif f_type == 'success':
                t3_styles.append(('BACKGROUND', (0, r_idx), (-1, r_idx), colors.HexColor('#dcfce7')))
                t3_styles.append(('TEXTCOLOR', (0, r_idx), (-1, r_idx), colors.HexColor('#166534')))
                t3_styles.append(('FONTNAME', (0, r_idx), (-1, r_idx), 'Times-Bold'))
            elif f_type == 'docente':
                for i in range(num_d):
                    c_start = 1 + i * 3
                    t3_styles.append(('SPAN', (c_start, r_idx), (c_start + 2, r_idx)))
                t3_styles.append(('FONTNAME', (0, r_idx), (-1, r_idx), 'Times-Italic'))
                t3_styles.append(('TEXTCOLOR', (0, r_idx), (-1, r_idx), colors.HexColor('#64748b')))
            r_idx += 1

        t3_styles.append(('LINEAFTER', (0, 0), (0, -1), 1.3, colors.HexColor('#1e3a8a')))
        for _i in range(num_d):
            t3_styles.append(('LINEAFTER', (3 + _i * 3, 0), (3 + _i * 3, -1), 1.3, colors.HexColor('#1e3a8a')))
        t3_styles.append(('LINEBELOW', (0, 1), (-1, 1), 1.3, colors.HexColor('#c9a227')))
        t3_styles.append(('LINEABOVE', (0, 7), (-1, 7), 1.3, colors.HexColor('#1e3a8a')))
        t3_styles.append(('BOX', (0, 0), (-1, -1), 1.4, colors.HexColor('#1e3a8a')))
        t3_table = Table(data_t3, colWidths=t3_widths)
        t3_table.setStyle(TableStyle(t3_styles))
        elements.append(t3_table)
        elements.append(Spacer(1, 0.2 * cm))

    # 7. TABELA 4: Relação Nominal dos Alunos e Deliberação do Conselho
    style_sec_nom = ParagraphStyle('SecNomHdr', fontName='Times-Bold', fontSize=9.5, leading=12, alignment=1, textColor=colors.HexColor('#1e3a8a'))
    elements.append(Paragraph("<b>RELAÇÃO NOMINAL DOS ALUNOS E DELIBERAÇÃO DO CONSELHO</b>", style_sec_nom))
    elements.append(Spacer(1, 0.2 * cm))

    headers_alunos = [
        Paragraph('<b>Nº</b>', ParagraphStyle('H1', fontName='Times-Bold', fontSize=8, alignment=1, textColor=colors.whitesmoke)),
        Paragraph('<b>Nome Completo do Aluno</b>', ParagraphStyle('H2', fontName='Times-Bold', fontSize=8, textColor=colors.whitesmoke)),
        Paragraph('<b>Média Final</b>', ParagraphStyle('H3', fontName='Times-Bold', fontSize=8, alignment=1, textColor=colors.whitesmoke)),
        Paragraph('<b>Comportamento</b>', ParagraphStyle('H4', fontName='Times-Bold', fontSize=8, alignment=1, textColor=colors.whitesmoke)),
        Paragraph('<b>Decisão do Conselho</b>', ParagraphStyle('H5', fontName='Times-Bold', fontSize=8, alignment=1, textColor=colors.whitesmoke)),
    ]
    tabela_alunos_data = [headers_alunos]

    style_td_num = ParagraphStyle('TDNum', fontName='Times-Roman', fontSize=10, alignment=1)
    style_td_nome = ParagraphStyle('TDNome', fontName='Times-Roman', fontSize=10, alignment=0)
    style_td_med = ParagraphStyle('TDMed', fontName='Times-Bold', fontSize=10, alignment=1)
    style_td_comp = ParagraphStyle('TDComp', fontName='Times-Roman', fontSize=10, alignment=1)

    for idx, aluno in enumerate(dados_alunos, start=1):
        res_val = str(aluno.get('resultado', 'Aprovado')).strip()
        cor = colors.HexColor('#dc2626') if res_val in ('Reprovado', 'R') else colors.HexColor('#15803d')
        style_res = ParagraphStyle('TDRes', fontName='Times-Bold', fontSize=10, alignment=1, textColor=cor)

        tabela_alunos_data.append([
            Paragraph(str(aluno.get('numero') or idx), style_td_num),
            Paragraph(aluno.get('nome', ''), style_td_nome),
            Paragraph(str(aluno.get('media_geral', '-')), style_td_med),
            Paragraph(str(aluno.get('comportamento', 'B') or 'B'), style_td_comp),
            Paragraph(res_val, style_res)
        ])

    esc_larg = largura_util / (27.5 * cm)
    t_alunos = Table(tabela_alunos_data, colWidths=[w * cm * esc_larg for w in (1.2, 12.6, 3.2, 3.5, 7.0)], repeatRows=1)
    t_alunos.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    elements.append(t_alunos)
    elements.append(Spacer(1, 0.25 * cm))

    # 8. Assinaturas Oficiais dos Membros do Conselho
    pres_final = p1 if p1 != '____________________' else (presidente or 'Presidente da Sessão')
    dir_turma_final = dt_turma if dt_turma != '____________________' else 'Director de Turma'
    sig_data = [
        ["O Presidente do Conselho", "O Secretário do Conselho", "O Director de Turma"],
        ["\n__________________________________", "\n__________________________________", "\n__________________________________"],
        [pres_final, "Secretário(a) Designado(a)", dir_turma_final]
    ]
    t_sig = Table(sig_data, colWidths=[largura_util / 3.0] * 3)
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
    ]))
    elements.append(KeepTogether(t_sig))

    # Construção do PDF com moldura simples e marca d'água oficial
    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 6. FICHA DO ALUNO (VERTICAL) ====================

def construir_elementos_ficha(aluno, escola, orientacao='portrait'):
    from common.utils.avaliacoes_mocambique import obter_disciplinas_plano_curricular

    styles = getSampleStyleSheet()
    elements = []

    # 1. Cabeçalho Oficial MEC
    esc_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    esc_prov = _obter_campo_escola(escola, 'provincia', 'Inhambane')
    esc_dist = _obter_campo_escola(escola, 'distrito', 'Massinga')
    elements.extend(gerar_cabecalho_mec(styles, esc_nome, esc_prov, esc_dist, compacto=True, escola=escola))

    style_title = ParagraphStyle('FichaTitle', parent=styles['Normal'], alignment=1, fontSize=12, leading=15, fontName='Times-Bold')
    elements.append(Paragraph("FICHA BIOGRÁFICA DO ALUNO", style_title))
    elements.append(Spacer(1, 0.25 * cm))

    # Obter dados acadêmicos (Classe, Área/Secção, Turma, Turno, Ano Lectivo)
    classe_str = getattr(aluno, 'classe', None) or (aluno.turma.grau_ano if getattr(aluno, 'turma', None) else None) or '---'
    area_str = getattr(aluno, 'area', None) or (aluno.turma.area if getattr(aluno, 'turma', None) else None) or '---'
    turma_str = aluno.turma.nome if getattr(aluno, 'turma', None) else '---'
    turno_str = (getattr(aluno.turma, 'turno', '') or '---').capitalize() if getattr(aluno, 'turma', None) else '---'
    ano_letivo_str = (getattr(aluno.turma, 'ano_letivo', None) if getattr(aluno, 'turma', None) else None) or getattr(escola, 'ano_letivo_ativo', None) or '---'
    nome_completo = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper()
    doc_ident = f"{getattr(aluno, 'tipo_documento', 'BI') or 'BI'} nº {getattr(aluno, 'numero_documento', None) or getattr(aluno, 'bi_numero', '---')}"
    naturalidade = f"{getattr(aluno, 'distrito', '') or '---'} / {getattr(aluno, 'provincia', '') or '---'}"
    resp_nome = getattr(aluno, 'nome_responsavel', '---') or '---'
    resp_cont = getattr(aluno, 'contato_responsavel', '---') or '---'

    # Tabela 1: Dados Biográficos e Identificação
    campos = [
        ('Nome Completo:', nome_completo),
        ('Número de Matrícula:', str(aluno.matricula)),
        ('Data de Nascimento:', _data(aluno.data_nascimento) or '---'),
        ('Género:', 'Masculino' if getattr(aluno, 'genero', 'M') == 'M' else 'Feminino'),
        ('Documento de Identificação:', doc_ident),
        ('Filiação (Pai):', getattr(aluno, 'pai', '---') or '---'),
        ('Filiação (Mãe):', getattr(aluno, 'mae', '---') or '---'),
        ('Naturalidade / Província:', naturalidade),
        ('Classe Actual:', str(classe_str)),
        ('Área / Secção de Estudos:', str(area_str)),
        ('Turma Actual / Turno:', f"{turma_str} ({turno_str}) | Ano Lectivo: {ano_letivo_str}"),
        ('Encarregado de Educação:', f"{resp_nome} (Contacto: {resp_cont})")
    ]

    tabela_data = []

    for label, val in campos:
        tabela_data.append([ParagrafoCompacto(label, 'Times-Bold', 10, 12, 0), ParagrafoCompacto(str(val), 'Times-Roman', 10, 12, 0)])

    t_bio = Table(tabela_data, colWidths=[6.6 * cm, 11.4 * cm])
    t_bio.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0, 0), (-1, -1), 1.0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.0),
    ]))
    elements.append(t_bio)
    elements.append(Spacer(1, 0.2 * cm))

    # Tabela 2: Plano Curricular & Disciplinas que Estuda
    style_sec = ParagraphStyle('SecFicha', parent=styles['Normal'], alignment=0, fontSize=9.0, leading=11, fontName='Times-Bold', textColor=colors.HexColor('#1e3a8a'))
    elements.append(Paragraph(f"<b>PLANO CURRICULAR & DISCIPLINAS ({str(classe_str).upper()} — {str(area_str).upper()})</b>", style_sec))
    elements.append(Spacer(1, 0.12 * cm))

    disciplinas = obter_disciplinas_plano_curricular(aluno, escola)
    headers_disc = [
        ParagrafoCompacto('<b>Nº</b>', 'Times-Bold', 9.5, 11, 1, colors.white),
        ParagrafoCompacto('<b>Código</b>', 'Times-Bold', 9.5, 11, 1, colors.white),
        ParagrafoCompacto('<b>Disciplina Curricular</b>', 'Times-Bold', 9.5, 11, 0, colors.white),
        ParagrafoCompacto('<b>Carga Horária</b>', 'Times-Bold', 9.5, 11, 1, colors.white),
    ]
    data_disc = [headers_disc]

    for d in disciplinas:
        data_disc.append([
            ParagrafoCompacto(str(d.get('numero', '-')), 'Times-Roman', 9.5, 11, 1),
            ParagrafoCompacto(str(d.get('codigo', '-')), 'Times-Roman', 9.5, 11, 1),
            ParagrafoCompacto(str(d.get('nome', '-')), 'Times-Roman', 9.5, 11, 0),
            ParagrafoCompacto(str(d.get('carga', '-')), 'Times-Roman', 9.5, 11, 1),
        ])

    t_disc = Table(data_disc, colWidths=[1.2 * cm, 2.8 * cm, 11.2 * cm, 2.8 * cm])
    disc_styles = [
        ('BACKGROUND', (0, 0), (-1, 0), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('TOPPADDING', (0, 0), (-1, -1), 0.8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0.8),
    ]
    for r_i in range(1, len(data_disc)):
        if r_i % 2 == 0:
            disc_styles.append(('BACKGROUND', (0, r_i), (-1, r_i), colors.HexColor('#f8fafc')))

    t_disc.setStyle(TableStyle(disc_styles))
    elements.append(t_disc)
    elements.append(Spacer(1, 0.2 * cm))

    # Assinaturas Oficiais
    sig_data = [
        ["A Secretaria Escolar", "O Aluno / Encarregado de Educação"],
        ["\n__________________________________", "\n__________________________________"],
        ["", ""]
    ]
    t_sig = Table(sig_data, colWidths=[9.0 * cm, 9.0 * cm])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
    ]))
    bottom_elements = [t_sig]
    elements.append(PushToBottomSpacer(bottom_elements, min_spacing=0.2 * cm))
    elements.extend(bottom_elements)
    return elements


@documento('ficha')
def gerar_ficha_pdf(aluno, escola, orientacao='portrait') -> bytes:
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='portrait')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    elements = construir_elementos_ficha(aluno, escola, orientacao=orientacao)
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 6-B. BOLETIM DE MATRÍCULA (VERTICAL) ====================

def linha_contactos_escola(escola):
    """«NUIT • Tel • Email • Localização» da instituição: o mesmo texto no recibo e no boletim."""
    dado = lambda *campos: _html_seguro(str(next((v for v in (getattr(escola, c, None) for c in campos) if v), '---')))
    return (f"NUIT: <b>{dado('nuit', 'nif_cnpj')}</b> &bull; Tel: <b>{dado('telefone')}</b> &bull; "
            f"Email: <b>{dado('email')}</b> &bull; Localização: <b>{dado('distrito')}, {dado('provincia')}</b>")


_VAO_BOLETIM = 0.2 * cm


def _largura_rotulos(linhas):
    return max(stringWidth(rotulo, 'Times-Bold', 10) for rotulo, _ in linhas) + 14


def _larguras_lado_a_lado(esquerda, direita, valor):
    """Divide os 18 cm pelas duas colunas conforme o texto de cada uma, com uma largura mínima por coluna."""
    precisa = [_largura_rotulos(linhas) + max(stringWidth(valor(c), 'Times-Roman', 10) for _, c in linhas)
               for linhas in (esquerda, direita)]
    util = 18.0 * cm - _VAO_BOLETIM
    l_esq = min(max(util * precisa[0] / sum(precisa), 7.6 * cm), util - 8.4 * cm)   # 8,4: o título do bloco 2
    return l_esq, util - l_esq


def _titulo_seccao(nome, largura=18.0 * cm):
    """Título de bloco do boletim, alinhado pela margem esquerda da sua tabela."""
    tabela = Table([[ParagrafoCompacto(nome, 'Times-Bold', 10, 13, 0, colors.HexColor('#1e3a8a'))]], colWidths=[largura])
    tabela.setStyle(TableStyle([
        ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    return tabela


def _tabela_campos(linhas, valor, largura):
    """Tabela «rótulo | valor»: o rótulo ocupa o que precisa e o valor fica com o resto (parte por palavras)."""
    rotulos = min(_largura_rotulos(linhas), largura * 0.6)
    tabela = Table([[ParagrafoCompacto(rotulo, 'Times-Bold', 10, 12, 0),
                     ParagrafoCompacto(_html_seguro(valor(chave)), 'Times-Roman', 10, 12, 0)]
                    for rotulo, chave in linhas], colWidths=[rotulos, largura - rotulos])
    tabela.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0, 0), (-1, -1), 1.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
    ]))
    return tabela


def _lado_a_lado(esquerda, direita, l_esq, l_dir):
    tabela = Table([[esquerda, '', direita]], colWidths=[l_esq, _VAO_BOLETIM, l_dir])
    tabela.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))
    return tabela


def construir_elementos_matricula(aluno, escola):
    """Modelo automático do Boletim de Matrícula. Campo sem registo não sai: nada se preenche à mão."""
    from .modelos_documento import valores_do_aluno

    styles = getSampleStyleSheet()
    # Só o cabeçalho leva letra pequena, para o boletim caber numa página sem reduzir o resto;
    # o nome da escola (última linha do cabeçalho) sai maior
    cabecalho = gerar_cabecalho_mec(
        styles, _obter_campo_escola(escola, 'nome', ''), _obter_campo_escola(escola, 'provincia', ''),
        _obter_campo_escola(escola, 'distrito', ''), compacto=True, escola=escola)
    nome_escola = [e for e in cabecalho if isinstance(e, _ReportLabParagraph)][-1]
    elements = [ParagrafoCompacto(e.text, e.style.fontName, *((11.5, 13.5) if e is nome_escola else (8, 9.4)), 1)
                if isinstance(e, _ReportLabParagraph) else e for e in cabecalho]
    for emblema in (e for e in elements if isinstance(e, RLImage)):
        emblema.drawWidth = emblema.drawHeight = 0.62 * cm
    # Contactos da instituição por baixo do nome da escola: a mesma linha do recibo, na letra deste cabeçalho
    elements.append(ParagrafoCompacto(linha_contactos_escola(escola), 'Times-Roman', 8, 9.4, 1, colors.HexColor('#475569')))
    foto = _imagem_de_aluno(aluno, 2.4 * cm, 3.0 * cm)
    if foto:
        canto = 2.6 * cm
        topo = Table([['', elements, foto]], colWidths=[canto, 18.0 * cm - 2 * canto, canto])
        topo.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('ALIGN', (1, 0), (1, 0), 'CENTER'), ('ALIGN', (2, 0), (2, 0), 'RIGHT'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements = [topo]
    elements.append(Spacer(1, 0.08 * cm))
    v = valores_do_aluno(aluno, escola)
    valor = lambda chave: str(v.get(chave) or '')
    ano = v.get('ano_lectivo')

    titulo = ParagraphStyle('MatTitulo', parent=styles['Normal'], alignment=1, fontSize=12, leading=15, fontName='Times-Bold')
    elements.append(Paragraph('BOLETIM DE MATRÍCULA' + (f' — ANO LECTIVO {ano}' if ano else ''), titulo))
    elements.append(Spacer(1, 0.06 * cm))

    blocos = (
        ('1. IDENTIFICAÇÃO DO ALUNO', (
            ('Nome completo', 'nome_completo'), ('Código do aluno', 'codigo_aluno'),
            ('Data de nascimento', 'data_nascimento'), ('Idade', 'idade'), ('Género', 'genero'),
            ('Tipo de documento', 'tipo_documento'), ('Número do documento', 'numero_documento'),
            ('NUIT', 'nuit'), ('Nacionalidade', 'nacionalidade'), ('Naturalidade', 'naturalidade'),
            ('Residência', 'morada'), ('Tipo de Deficiência', 'deficiencia'), ('Orfandade', 'orfandade'))),
        ('2. FILIAÇÃO E ENCARREGADO DE EDUCAÇÃO', (
            ('Nome do pai', 'pai'), ('Nome da mãe', 'mae'),
            ('Encarregado de Educação', 'encarregado'), ('Parentesco', 'parentesco'),
            ('Profissão do encarregado', 'profissao_encarregado'), ('Contacto', 'contacto_encarregado'))),
        ('3. DADOS DA MATRÍCULA', (
            ('Classe', 'classe'), ('Secção / Área', 'area'), ('Turma', 'turma'), ('Turno', 'turno'),
            ('Sala', 'sala'), ('Data da matrícula', 'data_matricula'), ('Repetente', 'repetente'),
            ('Última escola frequentada', 'ultima_escola'), ('Ano na última escola', 'ultima_escola_ano'))),
    )
    identificacao, filiacao, matricula = [(nome, [(r, c) for r, c in linhas if valor(c)]) for nome, linhas in blocos]
    titulado = lambda nome, largura, *corpo: [_titulo_seccao(nome, largura), Spacer(1, 0.06 * cm), *corpo]

    # 1 e 2 lado a lado
    if filiacao[1]:
        l_esq, l_dir = _larguras_lado_a_lado(identificacao[1], filiacao[1], valor)
        elements.append(_lado_a_lado(titulado(identificacao[0], l_esq, _tabela_campos(identificacao[1], valor, l_esq)),
                                     titulado(filiacao[0], l_dir, _tabela_campos(filiacao[1], valor, l_dir)),
                                     l_esq, l_dir))
    else:
        elements.extend(titulado(identificacao[0], 18.0 * cm, _tabela_campos(identificacao[1], valor, 18.0 * cm)))
    elements.append(Spacer(1, 0.07 * cm))

    # 3 em duas colunas, pela mesma ordem dos campos
    meio = (len(matricula[1]) + 1) // 2
    primeira, segunda = matricula[1][:meio], matricula[1][meio:]
    if segunda:
        l_esq, l_dir = _larguras_lado_a_lado(primeira, segunda, valor)
        elements.extend(titulado(matricula[0], 18.0 * cm, _lado_a_lado(
            _tabela_campos(primeira, valor, l_esq), _tabela_campos(segunda, valor, l_dir), l_esq, l_dir)))
    elif primeira:
        elements.extend(titulado(matricula[0], 18.0 * cm, _tabela_campos(primeira, valor, 18.0 * cm)))
    if valor('documentos_processo'):   # linha a toda a largura: o nome do campo é comprido
        entregue = Table([[ParagrafoCompacto(
            '<b>Documentação do Processo Individual entregue:</b> ' + _html_seguro(valor('documentos_processo')),
            'Times-Roman', 10, 12, 0)]], colWidths=[18.0 * cm])
        entregue.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
            ('TOPPADDING', (0, 0), (-1, -1), 1.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
        ]))
        elements.append(entregue)
    elements.append(Spacer(1, 0.07 * cm))

    from apps.alunos.inscricao import disciplinas_de_matricula, disciplinas_por_area, e_repetente
    grupos = disciplinas_por_area(aluno, escola)
    disciplinas = [] if grupos else disciplinas_de_matricula(aluno, escola) if (v.get('classe') or v.get('turma')) else []
    if grupos:   # 1.º Ciclo com exame: uma coluna por área (CCS | MCN | AP)
        from apps.pautas.services import AREAS_EXAME_1_CICLO
        elements.append(_titulo_seccao('4. DISCIPLINAS A FREQUENTAR (REPETENTE)' if e_repetente(aluno) else '4. DISCIPLINAS'))
        elements.append(Spacer(1, 0.06 * cm))
        cabecalhos, colunas, numero = [], [], 0
        for sigla, nomes in grupos:
            titulo_area = AREAS_EXAME_1_CICLO.get(sigla, {}).get('titulo', '').split(' - ', 1)[-1]
            cabecalhos.append(ParagrafoCompacto(f'{sigla} — {titulo_area}' if titulo_area else sigla,
                                                'Times-Bold', 9, 10.5, 1, colors.white))
            coluna = []
            for nome in nomes:
                numero += 1
                coluna.append(ParagrafoCompacto(f'{numero}. {_html_seguro(nome)}', 'Times-Roman', 9.5, 11, 0))
            colunas.append(coluna)
        altura = max(len(c) for c in colunas)
        tabela = Table([cabecalhos] + [[c[i] if i < len(c) else '' for c in colunas] for i in range(altura)],
                       colWidths=[18.0 * cm / len(colunas)] * len(colunas))
        tabela.setStyle(TableStyle([
            ('BOX', (0, 0), (-1, -1), 1.2, colors.HexColor('#1e3a8a')),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#94a3b8')),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
            ('LINEBELOW', (0, 0), (-1, 0), 1.2, colors.HexColor('#c9a227')),
            ('VALIGN', (0, 0), (-1, 0), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ]))
        elements.append(tabela)
    if disciplinas:
        elements.append(_titulo_seccao('4. DISCIPLINAS A FREQUENTAR (REPETENTE)' if e_repetente(aluno) else '4. DISCIPLINAS'))
        elements.append(Spacer(1, 0.06 * cm))
        celulas = [ParagrafoCompacto(f"{i}. {_html_seguro(d.get('nome', ''))}", 'Times-Roman', 9.5, 11, 0)
                   for i, d in enumerate(disciplinas, 1)]
        if len(celulas) % 2:
            celulas.append('')
        meio = len(celulas) // 2
        tabela = Table([[celulas[i], celulas[meio + i]] for i in range(meio)], colWidths=[9.0 * cm, 9.0 * cm])
        tabela.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ]))
        elements.append(tabela)

    processado = Paragraph(
        f"Processado por Computador aos {datetime.datetime.now().strftime('%d/%m/%Y às %H:%M:%S')} &bull; Autenticação Digital SIGEIMA",
        ParagraphStyle('ProcessadoMatricula', alignment=1, fontSize=8, leading=10, fontName='Times-Italic', textColor=colors.HexColor('#64748b'))
    )
    # Por baixo do traço: o nome registado do Chefe da Secretaria e do Director (o do aluno não; sem registo, fica em branco).
    quem = assinantes_da_escola(escola)
    estilo_nome = ParagraphStyle('NomeAssinante', alignment=1, fontSize=9, leading=10, fontName='Times-Roman')
    nomes = ['', Paragraph(_html_seguro(quem['chefe_nome']), estilo_nome), Paragraph(_html_seguro(quem['director_nome']), estilo_nome)]
    assinaturas = Table([
        ['O Aluno / Encarregado de Educação',
         ('A' if quem['chefe_genero'].upper().startswith('F') else 'O') + ' Chefe da Secretaria', 'O Director da Escola'],
        ['\n_______________________', '\n_______________________', '\n_______________________'],
        nomes,
        [processado, '', ''],   # última coisa do boletim, depois das três assinaturas
    ], colWidths=[6.0 * cm] * 3)
    assinaturas.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 0),
        ('BOTTOMPADDING', (0, 1), (-1, 1), 0),
        ('TOPPADDING', (0, 2), (-1, 2), 0),
        ('BOTTOMPADDING', (0, 2), (-1, 2), 0),
        ('SPAN', (0, 3), (-1, 3)),
        ('TOPPADDING', (0, 3), (-1, 3), 0),
        ('BOTTOMPADDING', (0, 3), (-1, 3), 0),
        ('TOPPADDING', (0, 0), (-1, 0), 0),
    ]))
    return [_PaginaUnica(elements, assinaturas)]


class _PaginaUnica(Flowable):
    """Boletim sempre numa só folha: o corpo encolhe o necessário e as assinaturas ficam no fundo."""

    def __init__(self, corpo, rodape, folga=0.12 * cm):
        super().__init__()
        self.corpo, self.rodape, self.folga = corpo, rodape, folga

    def wrap(self, availWidth, availHeight):
        self.width, self.height = availWidth, availHeight - 1   # 1 pt de margem contra arredondamentos
        _, self._h_rodape = self.rodape.wrapOn(self.canv, availWidth, self.height)
        livre = self.height - self._h_rodape - self.folga
        self._caixa = KeepInFrame(availWidth, livre, self.corpo, mode='shrink', hAlign='CENTER')
        _, self._h_corpo = self._caixa.wrapOn(self.canv, availWidth, livre)
        return self.width, self.height

    def draw(self):
        self._caixa.drawOn(self.canv, 0, self.height - self._h_corpo)
        self.rodape.drawOn(self.canv, (self.width - self.rodape._width) / 2, 0)


def _imagem_de_aluno(aluno, largura=3.0 * cm, altura=3.8 * cm):
    """Fotografia meio corpo do aluno, sem deformar; None quando não há (ou está ilegível)."""
    dados = getattr(aluno, 'foto_base64', '') or ''
    if not dados:
        return None
    try:
        conteudo = base64.b64decode(dados.split(',', 1)[-1])
        with Image.open(io.BytesIO(conteudo)) as imagem:
            l, a = imagem.size
        escala = min(largura / l, altura / a)
        return RLImage(io.BytesIO(conteudo), width=l * escala, height=a * escala)
    except Exception:
        return None


def _html_seguro(texto):
    return str(texto).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


@documento('ficha')
def gerar_matricula_pdf(aluno, escola, orientacao='portrait') -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=obter_tamanho_pagina(orientacao, padrao='portrait'),
                            rightMargin=1.5 * cm, leftMargin=1.5 * cm, topMargin=0.5 * cm, bottomMargin=0.5 * cm)
    doc.build(construir_elementos_matricula(aluno, escola))
    return buffer.getvalue()


# ==================== 7. RECIBO DE PAGAMENTO (VERTICAL) ====================

def construir_elementos_recibo(pagamento, escola, orientacao='portrait', escala=1.0, denso=False, meia_folha=False,
                               reservar_carimbo=False):
    """Elementos do recibo.

    Por omissão segue a norma geral dos PDF do SIGEIMA (12 pt, entrelinha 18). Quando o conteúdo não cabe numa só página
    (descrição, nomes ou designação da escola compridos) usa-se o modo `denso` (o mesmo das pautas e actas: tamanhos
    pedidos, sem a padronização de 12 pt), com `escala` ≤ 1 a reduzir letras e espaços por degraus.
    """
    from .numero_extenso import formatar_valor_com_extenso
    from apps.pagamentos.referencias import tipo_da_referencia
    grupos = []
    # No modo denso, Paragraph / ParagraphStyle / TableStyle passam a respeitar os tamanhos pedidos
    Paragraph, ParagraphStyle, TableStyle = (
        (_paragrafo_denso, _estilo_denso, _ReportLabTableStyle) if denso
        else (globals()['Paragraph'], globals()['ParagraphStyle'], globals()['TableStyle']))
    styles = getSampleStyleSheet()
    elements = []
    fs = lambda x: round(x * escala, 2)   # corpo e entrelinha à escala

    # Determinação estrita do estado de liquidação e conformidade de pagamento
    status_raw = str(getattr(pagamento, 'status', '')).upper().strip()
    valor_pago_val = float(getattr(pagamento, 'valor_pago', 0) or 0)
    tem_data_pag = bool(getattr(pagamento, 'data_pagamento', None))
    is_pago = (status_raw == 'PAGO') and (tem_data_pag or valor_pago_val > 0)

    # Dados sincronizados da Instituição
    nome_escola = getattr(escola, 'nome', 'Instituição de Ensino')
    provincia = getattr(escola, 'provincia', '') or '---'
    distrito = getattr(escola, 'distrito', '') or '---'
    nuit = getattr(escola, 'nuit', None) or getattr(escola, 'nif_cnpj', None) or '---'
    telefone = getattr(escola, 'telefone', None) or '---'
    email = getattr(escola, 'email', None) or '---'

    # No duplicado cada via tem só meia folha: o cabeçalho sai com letra e logótipo menores
    tamanhos_cab = (fs(8.5), fs(7.8), 0.85 * cm * escala) if meia_folha else None
    elements.extend(gerar_cabecalho_mec(styles, nome_escola, provincia, distrito, compacto=True, escola=escola,
                                        tamanhos=tamanhos_cab))

    # Dados de contacto institucional no cabeçalho
    info_inst = linha_contactos_escola(escola)
    elements.append(Paragraph(info_inst, ParagraphStyle('RecInst', parent=styles['Normal'], alignment=1, fontSize=fs(8), leading=fs(10), fontName='Times-Roman', textColor=colors.HexColor('#475569'))))
    elements.append(Spacer(1, 0.15 * cm))

    # Número do recibo e título
    # Recibo (REC-AAAA-NNNNN) só depois de pago; antes, a cobrança tem a sua Guia (GC-AAAA-NNNNN)
    from apps.pagamentos.numeracao import numero_do_documento
    _, num_rec = numero_do_documento(pagamento)
    if is_pago:
        titulo_doc = f"RECIBO DE PAGAMENTO OFICIAL — {num_rec}"
        banner_html = '<font color="#15803d"><b>SITUAÇÃO: PAGO (LIQUIDADO COM SUCESSO)</b></font>'
        banner_bg = colors.HexColor('#dcfce7')
        banner_border = colors.HexColor('#16a34a')
        estado_str = '<font color="#15803d"><b>PAGO</b></font>'
        val_liq = getattr(pagamento, 'valor_pago', None) or pagamento.valor
        valor_liquidado_str = f"<b>{formatar_valor_com_extenso(val_liq, 'MZN')}</b>"
        metodo_str = str(getattr(pagamento, 'metodo_pagamento', None) or '---')
        data_confirmacao_str = _data(getattr(pagamento, 'data_pagamento', None) or pagamento.created_at)
    else:
        titulo_doc = f"GUIA DE COBRANÇA (NÃO PAGO) — {num_rec}"
        banner_html = '<font color="#991b1b"><b>SITUAÇÃO: NÃO PAGO (PENDENTE DE LIQUIDAÇÃO)</b></font>'
        banner_bg = colors.HexColor('#fee2e2')
        banner_border = colors.HexColor('#dc2626')
        estado_str = '<font color="#b91c1c"><b>NÃO PAGO</b></font>'
        valor_liquidado_str = '<font color="#b91c1c"><b>0 MZN (Zero meticais) &bull; Aguardando Liquidação</b></font>'
        metodo_str = 'Pendente de Liquidação'
        data_confirmacao_str = 'Aguardando Liquidação / Confirmação'

    valor_cobrado_str = f"<b>{formatar_valor_com_extenso(pagamento.valor, 'MZN')}</b>"

    style_title = ParagraphStyle('RecTitle', parent=styles['Normal'], alignment=1, fontSize=fs(11), leading=fs(13), fontName='Times-Bold')
    elements.append(Paragraph(titulo_doc, style_title))
    elements.append(Spacer(1, 0.15 * cm))

    # Banner visual de estado (PAGO vs NÃO PAGO)
    t_banner = Table([[Paragraph(banner_html, ParagraphStyle('BannerP', parent=styles['Normal'], alignment=1, fontSize=fs(9.5), leading=fs(11)))]], colWidths=[18.0 * cm])
    t_banner.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), banner_bg),
        ('BOX', (0, 0), (-1, -1), 1.0, banner_border),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, -1), fs(2.5)),
        ('BOTTOMPADDING', (0, 0), (-1, -1), fs(2.5)),
    ]))
    elements.append(t_banner)
    elements.append(Spacer(1, 0.15 * cm))

    # Dados sincronizados do Aluno / Usuário
    aluno = getattr(pagamento, 'aluno', None)
    nome_aluno = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper() if aluno else '---'
    matricula = aluno.matricula if aluno else '---'
    turma_nome = aluno.turma.nome if aluno and aluno.turma else '---'
    grau_ano = getattr(aluno.turma, 'grau_ano', '') if aluno and aluno.turma else ''
    turma_completa = f"{turma_nome} ({grau_ano})" if grau_ano else turma_nome
    if aluno:
        from apps.alunos.inscricao import disciplinas_por_area, nomes_das_areas
        grupos = disciplinas_por_area(aluno, escola)
        # Secção/Área de estudo consta no recibo (1.º Ciclo com exame: as áreas que o aluno faz)
        turma_completa += f' · Secção/Área: {nomes_das_areas(grupos)}' if grupos else sufixo_area(aluno)
    turno_sala = f"{getattr(aluno.turma, 'turno', '---')} &bull; Sala: {getattr(aluno.turma, 'sala', '---')}" if aluno and aluno.turma else '---'
    encarregado = (aluno.nome_responsavel or aluno.pai or aluno.mae or '---') if aluno else '---'

    style_l = ParagraphStyle('RL', fontName='Times-Bold', fontSize=fs(8.5), leading=fs(10.5))
    style_v = ParagraphStyle('RV', fontName='Times-Roman', fontSize=fs(8.5), leading=fs(10.5))

    # Tabela compacta de 4 colunas (largura total 18cm). A escola e a localização já estão no cabeçalho.
    tabela_data = [
        [Paragraph('Nome do Aluno:', style_l), Paragraph(f"<b>{nome_aluno}</b>", style_v),
         Paragraph('Nº de Matrícula:', style_l), Paragraph(matricula, style_v)],
        [Paragraph('Turma / Classe:', style_l), Paragraph(turma_completa, style_v),
         Paragraph('Turno / Instalações:', style_l), Paragraph(turno_sala, style_v)],
        [Paragraph('Encarregado de Educação:', style_l), Paragraph(encarregado, style_v),
         Paragraph('Mês de Referência:', style_l), Paragraph(str(getattr(pagamento, 'mes_referencia', '---') or '---'), style_v)],
        [Paragraph('Descrição do Serviço:', style_l), Paragraph(getattr(pagamento, 'descricao', 'Mensalidade / Propina Escolar') or 'Mensalidade / Propina Escolar', style_v),
         Paragraph('Forma de Pagamento:', style_l), Paragraph(metodo_str, style_v)],
        [Paragraph('Data de Vencimento:', style_l), Paragraph(_data(getattr(pagamento, 'data_vencimento', None)) or '---', style_v),
         Paragraph('Data de Confirmação:', style_l), Paragraph(data_confirmacao_str, style_v)],
        [Paragraph('Situação / Estado:', style_l), Paragraph(estado_str, style_v),
         Paragraph('Nº do Recibo:' if is_pago else 'Nº da Guia:', style_l), Paragraph(f"<b>{num_rec}</b>", style_v)],
        [Paragraph('Valor Total Cobrado:', style_l), Paragraph(valor_cobrado_str, style_v), '', ''],
        [Paragraph('Valor Liquidado:', style_l), Paragraph(valor_liquidado_str, style_v), '', '']
    ]

    # Recibo de matrícula do 1.º Ciclo com exame: as disciplinas, área a área
    linhas_area = []
    if aluno and tipo_da_referencia(getattr(pagamento, 'mes_referencia', '')) == 'MATRICULA':
        for sigla, nomes in grupos:
            linhas_area.append(len(tabela_data))
            tabela_data.append([Paragraph(f'Disciplinas ({sigla}):', style_l),
                                Paragraph(_html_seguro(', '.join(nomes)), style_v), '', ''])

    t = Table(tabela_data, colWidths=[3.8 * cm, 5.2 * cm, 3.8 * cm, 5.2 * cm])
    t.setStyle(TableStyle([
        *[('SPAN', (1, i), (3, i)) for i in linhas_area],
        ('SPAN', (1, 6), (3, 6)),
        ('SPAN', (1, 7), (3, 7)),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f8fafc')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0, 0), (-1, -1), fs(2.2)),
        ('BOTTOMPADDING', (0, 0), (-1, -1), fs(2.2)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 0.18 * cm))

    # Aviso informativo oficial (NÃO PAGO vs PAGO)
    if not is_pago:
        aviso_texto = (
            "<b>ATENÇÃO:</b> Esta guia de cobrança indica expressamente <b>NÃO PAGO</b>. "
            "O presente documento comprova a emissão da cobrança, mas <b>NÃO é recibo nem constitui quitação de dívida</b>: "
            "o recibo só é emitido depois de o pagamento ser efectuado e confirmado no sistema oficial SIGEIMA."
        )
        aviso_bg = colors.HexColor('#fff1f2')
        aviso_border = colors.HexColor('#fda4af')
        aviso_color = colors.HexColor('#9f1239')
    else:
        aviso_texto = (
            "<b>COMPROVATIVO DE QUITAÇÃO:</b> Certifica-se para os devidos efeitos que o valor acima indicado "
            "foi devidamente liquidado e confirmado no sistema oficial de pagamentos do SIGEIMA."
        )
        aviso_bg = colors.HexColor('#f0fdf4')
        aviso_border = colors.HexColor('#86efac')
        aviso_color = colors.HexColor('#166534')

    t_aviso = Table([[Paragraph(f"<font color='{aviso_color}'>{aviso_texto}</font>", ParagraphStyle('AvisoP', fontName='Times-Roman', fontSize=fs(7.5), leading=fs(9.5)))]], colWidths=[18.0 * cm])
    t_aviso.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), aviso_bg),
        ('BOX', (0, 0), (-1, -1), 0.8, aviso_border),
        ('TOPPADDING', (0, 0), (-1, -1), fs(2.5)),
        ('BOTTOMPADDING', (0, 0), (-1, -1), fs(2.5)),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_aviso)
    elements.append(Spacer(1, 0.15 * cm))

    # Autenticação digital e carimbo de tempo sincronizado
    carimbo_dt = datetime.datetime.now().strftime('%d/%m/%Y às %H:%M:%S')
    p_autenticacao = Paragraph(
        f"Processado por Computador aos {carimbo_dt} &bull; Autenticação Digital SIGEIMA",
        ParagraphStyle('Autenticacao', parent=styles['Normal'], alignment=1, fontSize=fs(7), leading=fs(9), fontName='Times-Italic', textColor=colors.HexColor('#64748b'))
    )
    sig_data = [
        ["A Secretaria / Tesouraria", "O Utente / Pagador"],
        ["\n__________________________________", "\n__________________________________"],
        ["Assinatura e Carimbo Oficial", "Assinatura"]
    ]
    larguras_sig, alturas_sig = [9.0 * cm, 9.0 * cm], None
    # Por baixo do traço da Secretaria: o nome registado do Chefe da Secretaria (o do pagador não; sem registo, nada).
    chefe = assinantes_da_escola(escola)['chefe_nome']
    if chefe:
        estilo_nome = ParagraphStyle('ReciboAssinante', alignment=1, fontSize=fs(8.5), leading=fs(10.5), fontName='Times-Roman')
        sig_data.insert(2, [Paragraph(_html_seguro(chefe), estilo_nome), ''])
    if reservar_carimbo:
        # Em meia folha não sobra sítio para o carimbo: abre-se um espaço ao centro, entre as duas assinaturas
        sig_data = [[esq, '', dir_] for esq, dir_ in sig_data]
        larguras_sig, alturas_sig = [6.25 * cm, 5.5 * cm, 6.25 * cm], [None, 1.8 * cm] + [None] * (len(sig_data) - 2)
    t_sig = Table(sig_data, colWidths=larguras_sig, rowHeights=alturas_sig)
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), fs(8.5)),
        ('LEADING', (0, 0), (-1, -1), fs(10.5)),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))

    bottom_elements = [
        p_autenticacao,
        Spacer(1, 0.2 * cm),
        t_sig
    ]
    elements.append(PushToBottomSpacer(bottom_elements, min_spacing=0.2 * cm))
    elements.extend(bottom_elements)
    return elements


# O recibo é sempre de UMA só página. Primeiro tenta-se o aspecto normal (12 pt); se o conteúdo não couber, passa-se ao
# modo denso e reduzem-se letras e espaços por degraus até caber. (escala, denso)
ESCALAS_RECIBO = ((1.0, False), (1.0, True), (0.92, True), (0.84, True), (0.76, True), (0.68, True), (0.6, True), (0.52, True))


def _altura_dos_elementos(elementos, largura):
    """Altura total dos elementos (sem o espaçador que empurra o fecho para baixo, que é o que sobra da página)."""
    total = 0
    for el in elementos:
        if isinstance(el, PushToBottomSpacer):
            continue
        try:
            _, h = el.wrap(largura, 10000)
        except Exception:
            continue
        total += h + getattr(el, 'spaceBefore', 0) + getattr(el, 'spaceAfter', 0)
    return total


def elementos_recibo_numa_pagina(pagamento, escola, orientacao='portrait', margem_vertical=1.0 * cm, margem_lateral=1.5 * cm):
    """Elementos do recibo na primeira escala em que cabem numa só página (para o recibo avulso e para os lotes)."""
    largura_pag, altura_pag = obter_tamanho_pagina(orientacao, padrao='portrait')
    util_h = altura_pag - 2 * margem_vertical - 12 - 4      # 12 = enchimento da moldura; 4 = folga de arredondamento
    util_w = largura_pag - 2 * margem_lateral - 12
    elementos = []
    for escala, denso in ESCALAS_RECIBO:
        elementos = construir_elementos_recibo(pagamento, escola, orientacao=orientacao, escala=escala, denso=denso)
        if _altura_dos_elementos(elementos, util_w) <= util_h:
            break
    return elementos


@documento('recibo')
def gerar_recibo_pdf(pagamento, escola, orientacao='portrait') -> bytes:
    pdf = b''
    for escala, denso in ESCALAS_RECIBO:
        pdf, paginas = _montar_recibo_pdf(pagamento, escola, orientacao, escala, denso)
        if paginas == 1:
            break
    return pdf


# Recibo em duplicado: cada via ocupa metade de uma folha A4 vertical
TAMANHO_MEIA_FOLHA = (A4[0], A4[1] / 2.0)


@documento('recibo')
def gerar_recibo_meia_folha_pdf(pagamento, escola, com_carimbo=False) -> bytes:
    """Uma via do recibo em meia folha A4 (com a sua marca de água), para o duplicado."""
    pdf = b''
    for escala, denso in ESCALAS_RECIBO[1:]:      # sempre denso: a padronização de 12 pt não cabe em meia folha
        pdf, paginas = _montar_recibo_pdf(pagamento, escola, 'portrait', escala, denso, meia_folha=True,
                                          reservar_carimbo=com_carimbo)
        if paginas == 1:
            break
    return pdf


def duplicar_na_mesma_folha(pdf) -> bytes:
    """Duas vias do mesmo documento numa folha A4 vertical, uma em cada metade, com a linha de corte ao meio.

    Recebe a via já pronta (com o carimbo, se o houver), por isso as duas saem iguais. Uma via em página inteira
    (modelo importado pela escola) é recortada ao que tem desenhado e reduzida para caber na metade.
    """
    try:
        import pymupdf as fitz
    except ImportError:  # versões antigas do PyMuPDF
        import fitz
    from apps.tenants.identidade_visual import _caixa_do_conteudo
    largura, altura = A4
    metade = altura / 2.0
    origem = fitz.open(stream=pdf, filetype='pdf')
    destino = fitz.open()
    for numero, pagina in enumerate(origem):
        recorte, folga = pagina.rect, 0.0
        if pagina.rect.height > metade + 1:
            folga = 0.6 * cm
            caixa = _caixa_do_conteudo(pagina)
            if caixa:
                x0, y0, x1, y1 = caixa
                alto = pagina.rect.height
                recorte = fitz.Rect(x0 - 6, alto - y1 - 6, x1 + 6, alto - y0 + 6) & pagina.rect
        folha = destino.new_page(width=largura, height=altura)
        for topo in (0.0, metade):
            alvo = fitz.Rect(folga, topo + folga, largura - folga, topo + metade - folga)
            folha.show_pdf_page(alvo, origem, numero, clip=recorte)
        folha.draw_line((0.3 * cm, metade), (largura - 0.3 * cm, metade), color=(0.45, 0.45, 0.45),
                        width=0.6, dashes='[4 3] 0')
    saida = destino.tobytes(garbage=3, deflate=True)
    destino.close()
    origem.close()
    return saida


def _montar_recibo_pdf(pagamento, escola, orientacao, escala, denso=False, meia_folha=False,
                       reservar_carimbo=False):
    """Um recibo à escala dada. Devolve (bytes do PDF, número de páginas)."""
    buffer = io.BytesIO()
    page_size = TAMANHO_MEIA_FOLHA if meia_folha else obter_tamanho_pagina(orientacao, padrao='portrait')
    margem_lateral = 1.2 * cm if meia_folha else 1.5 * cm
    margem_vertical = 0.95 * cm if meia_folha else 1.0 * cm
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=margem_lateral,
        leftMargin=margem_lateral,
        topMargin=margem_vertical,
        bottomMargin=margem_vertical
    )
    elements = construir_elementos_recibo(pagamento, escola, orientacao=orientacao, escala=escala, denso=denso,
                                          meia_folha=meia_folha, reservar_carimbo=reservar_carimbo)
    paginas = {'n': 0}

    status_raw = str(getattr(pagamento, 'status', '')).upper().strip()
    valor_pago_val = float(getattr(pagamento, 'valor_pago', 0) or 0)
    tem_data_pag = bool(getattr(pagamento, 'data_pagamento', None))
    is_pago = (status_raw == 'PAGO') and (tem_data_pag or valor_pago_val > 0)

    # Marca d'água no canvas: 'NÃO PAGO' ou 'PAGO'
    def desenhar_recibo_background(canvas, d_doc):
        paginas['n'] += 1
        desenhar_moldura_e_marca_dagua(canvas, d_doc, moldura='simples', marca_dagua=True, escola=escola)
        canvas.saveState()
        w, h = d_doc.pagesize
        canvas.setFont("Times-Bold", 44 if meia_folha else 58)
        if not is_pago:
            canvas.setFillColor(colors.HexColor('#dc2626'))
            canvas.setFillAlpha(0.12)
            canvas.translate(w / 2.0, h / 2.0)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "NÃO PAGO")
        else:
            canvas.setFillColor(colors.HexColor('#16a34a'))
            canvas.setFillAlpha(0.08)
            canvas.translate(w / 2.0, h / 2.0)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "PAGO")
        canvas.restoreState()

    doc.build(elements, onFirstPage=desenhar_recibo_background, onLaterPages=desenhar_recibo_background)
    buffer.seek(0)
    return buffer.getvalue(), paginas['n']


# ==================== 8. CADERNETA DE AVALIAÇÃO CONTÍNUA DO PROFESSOR (PDF HORIZONTAL) ====================

@documento('estatistica')
def gerar_estatisticas_gerais_pdf(escola, ano_letivo, periodo, stats_data, orientacao='landscape') -> bytes:
    """Mapa consolidado de rendimento (escola, classes, turmas e disciplinas) em A4."""
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='landscape')
    doc = _ReportLabSimpleDocTemplate(
        buffer, pagesize=page_size,
        rightMargin=1.0 * cm, leftMargin=1.0 * cm, topMargin=0.8 * cm, bottomMargin=0.8 * cm
    )
    styles = getSampleStyleSheet()
    esc_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    esc_prov = _obter_campo_escola(escola, 'provincia', 'Inhambane')
    esc_dist = _obter_campo_escola(escola, 'distrito', 'Massinga')
    elements = list(gerar_cabecalho_mec(styles, esc_nome, esc_prov, esc_dist, compacto=True, escola=escola))

    periodo_rotulo = 'MÉDIA ANUAL / MFD' if str(periodo).upper() in ('GLOBAL', 'ANUAL', 'MFD') else str(periodo)
    s_tit = _estilo_denso('EstTit', parent=styles['Normal'], alignment=1, fontSize=13, leading=16, fontName='Times-Bold')
    s_sub = _estilo_denso('EstSub', parent=styles['Normal'], alignment=1, fontSize=10, leading=12.5, fontName='Times-Roman')
    s_sec = _estilo_denso('EstSec', parent=styles['Normal'], fontSize=11, leading=14, fontName='Times-Bold', textColor=colors.HexColor('#1e3a8a'))
    s_c = _estilo_denso('EstC', fontName='Times-Roman', fontSize=10.5, leading=12.5, alignment=1)
    s_l = _estilo_denso('EstL', fontName='Times-Roman', fontSize=10.5, leading=12.5, alignment=0)
    s_h = _estilo_denso('EstH', fontName='Times-Bold', fontSize=10, leading=12, alignment=1, textColor=colors.white)
    ciclo_rotulo = (stats_data or {}).get('cicloRotulo') or ''
    elements.append(Paragraph('MAPA CONSOLIDADO DO RENDIMENTO E APROVEITAMENTO PEDAGÓGICO'
                              + (f' — {ciclo_rotulo.upper()}' if ciclo_rotulo else ''), s_tit))
    elements.append(Paragraph(
        f"Ano Lectivo: {ano_letivo} | Período: {periodo_rotulo} | Data de Emissão: {datetime.date.today().strftime('%d/%m/%Y')}", s_sub))
    elements.append(Spacer(1, 0.2 * cm))

    largura = page_size[0] - 2.0 * cm

    from reportlab.pdfbase.pdfmetrics import stringWidth
    NAVY = colors.HexColor('#1e3a8a')
    OURO = colors.HexColor('#c9a227')
    # Colunas onde começa um novo grupo de dados (linha vertical mais forte): separa Inscritos | Avaliados | Aprovados | Reprovados
    GRUPOS = {'1': (2, 3, 5), '2': (1, 4, 5, 7), '3': (3, 5, 7), '4': (1, 4, 6, 8)}

    def _tabela(titulo, cabecalhos, linhas, vazio, col_esq=(0,)):
        elements.append(Spacer(1, 0.1 * cm))
        elements.append(Paragraph(titulo, s_sec))
        elements.append(Spacer(1, 0.1 * cm))
        n = len(cabecalhos)
        dados = [[Paragraph(h, s_h) for h in cabecalhos]]
        if not linhas:
            dados.append([Paragraph(vazio, s_l)] + [Paragraph('', s_c)] * (n - 1))
        for ln in linhas:
            dados.append([Paragraph(str(v), s_l if i in col_esq else s_c) for i, v in enumerate(ln)])

        # Larguras ajustadas ao conteúdo: cada coluna cabe a palavra mais comprida; o resto reparte-se pelo conteúdo
        minimo, natural = [], []
        for ci in range(n):
            palavras = re.sub(r'<[^>]+>', '', str(cabecalhos[ci])).split() or ['']
            w_min = max(stringWidth(w, 'Times-Bold', 10) for w in palavras) + 10
            textos = [re.sub(r'<[^>]+>', '', str(ln[ci])) for ln in linhas if ci < len(ln)] or ['']
            w_nat = max([stringWidth(t, 'Times-Roman', 10.5) for t in textos] + [stringWidth(' '.join(palavras), 'Times-Bold', 10)]) + 12
            minimo.append(w_min)
            natural.append(max(w_nat, w_min))
        total_nat = sum(natural)
        if total_nat > largura:
            livre = largura - sum(minimo)
            excesso = total_nat - sum(minimo)
            larguras = [m + (nt - m) * (livre / excesso if excesso > 0 else 0) for m, nt in zip(minimo, natural)]
        else:
            sobra = largura - total_nat
            larguras = [nt + sobra * (nt / total_nat) for nt in natural]
        larguras[-1] += largura - sum(larguras)

        t = Table(dados, colWidths=larguras, repeatRows=1)
        estilo = [
            ('BACKGROUND', (0, 0), (-1, 0), identidade_visual.cor_titulo(NAVY)),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#94a3b8')),
            ('BOX', (0, 0), (-1, -1), 1.4, NAVY),
            ('LINEBELOW', (0, 0), (-1, 0), 1.4, OURO),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f1f5f9')]),
        ]
        for gc in GRUPOS.get(str(titulo)[:1], ()):
            if gc < n - 1:
                estilo.append(('LINEAFTER', (gc, 0), (gc, -1), 1.3, NAVY))
        if not linhas:
            estilo.append(('SPAN', (0, 1), (-1, 1)))
        t.setStyle(TableStyle(estilo))
        elements.append(t)
        elements.append(Spacer(1, 0.2 * cm))

    ge = stats_data.get('geralEscola', {}) or {}
    ins, ava, apr, rep = (ge.get(k, {}) or {} for k in ('inscritos', 'avaliados', 'aprovados', 'reprovados'))
    _tabela('1. RESUMO GLOBAL DA ESCOLA',
            ['Inscritos (H)', 'Inscritos (M)', 'Inscritos Total', 'Avaliados Total', 'Aprovados', '% Aprov.', 'Reprovados', '% Reprov.'],
            [[ins.get('h', 0), ins.get('m', 0), ins.get('total', 0), ava.get('total', 0),
              apr.get('total', 0), f"{apr.get('pct', 0)}%", rep.get('total', 0), f"{rep.get('pct', 0)}%"]],
            'Sem dados', col_esq=())

    def _cls(c):
        i, a, p, r = (c.get(k, {}) or {} for k in ('inscritos', 'avaliados', 'aprovados', 'reprovados'))
        return [f"{c.get('classe')} Classe", c.get('turmas', 0), i.get('h', 0), i.get('m', 0), i.get('total', 0),
                a.get('total', 0), p.get('total', 0), f"{p.get('pct', 0)}%", r.get('total', 0), f"{r.get('pct', 0)}%"]
    _tabela('2. RENDIMENTO POR CLASSE',
            ['Classe', 'Turmas', 'Inscritos (H)', 'Inscritos (M)', 'Inscritos Total', 'Avaliados', 'Aprovados', '% Aprov.', 'Reprovados', '% Reprov.'],
            [_cls(c) for c in stats_data.get('porClasse', [])], 'Sem classes registadas')

    def _trm(t):
        i, a, p, r = (t.get(k, {}) or {} for k in ('inscritos', 'avaliados', 'aprovados', 'reprovados'))
        return [t.get('turmaNome', ''), t.get('grau_ano', ''), t.get('turno', ''), t.get('directorTurma', '-'),
                i.get('total', 0), a.get('total', 0), p.get('total', 0), f"{p.get('pct', 0)}%",
                r.get('total', 0), f"{r.get('pct', 0)}%"]
    _tabela('3. APROVEITAMENTO PEDAGÓGICO POR TURMA',
            ['Turma', 'Classe', 'Turno', 'Director de Turma', 'Inscritos', 'Avaliados', 'Aprovados', '% Aprov.', 'Reprovados', '% Reprov.'],
            [_trm(t) for t in stats_data.get('porTurma', [])], 'Sem turmas activas', col_esq=(0, 3))

    def _dsc(d):
        a, p, r = (d.get(k, {}) or {} for k in ('avaliados', 'aprovados', 'reprovados'))
        med = d.get('mediaFinal')
        return [d.get('nome', ''), d.get('codigo', ''), a.get('h', 0), a.get('m', 0), a.get('total', 0),
                p.get('total', 0), f"{p.get('pct', 0)}%", r.get('total', 0), f"{r.get('pct', 0)}%",
                med if med is not None else '-']
    _tabela('4. RENDIMENTO COMPARATIVO POR DISCIPLINA',
            ['Disciplina', 'Código', 'Avaliados (H)', 'Avaliados (M)', 'Avaliados Total', 'Aprovados', '% Aprov.', 'Reprovados', '% Reprov.', 'Média Final'],
            [_dsc(d) for d in stats_data.get('porDisciplina', [])], 'Sem disciplinas registadas')

    sig = Table([['O Director Pedagógico (DAP)', 'O Chefe da Secretaria', 'O Director da Escola'],
                 ['\n______________________________'] * 3],
                colWidths=[largura / 3] * 3)
    sig.setStyle(TableStyle([('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
                             ('FONTSIZE', (0, 0), (-1, -1), 10)]))
    elements.append(KeepTogether([sig]))
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


@documento('caderneta')
def gerar_caderneta_pdf(caderneta_data: dict, orientacao='landscape') -> bytes:
    # Cabeçalhos da grelha em texto simples: usar o TableStyle original (a padronização global forçaria 12 pt e sobrepunha colunas)
    TableStyle = _ReportLabTableStyle
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='landscape')
    doc = _ReportLabSimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.0 * cm,
        leftMargin=1.0 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    styles = getSampleStyleSheet()
    elements = []

    escola_info = caderneta_data.get('escola') or {}
    escola = escola_info
    turma_info = caderneta_data.get('turma') or {}
    disc_info = caderneta_data.get('disciplina') or {}
    prof_info = caderneta_data.get('professor') or {}
    dt_info = caderneta_data.get('directorTurma') or {}
    ef_info = caderneta_data.get('efectivo') or {}
    alunos = caderneta_data.get('alunos') or []
    estatisticas = caderneta_data.get('estatisticasColunas') or {}

    esc_nome = (escola_info.get('nome') or 'ESCOLA SECUNDÁRIA').upper()
    prov = escola_info.get('provincia') or 'Inhambane'
    dist = escola_info.get('distrito') or 'Massinga'
    disc_nome = (disc_info.get('nome') or 'Disciplina').upper()
    disc_cod = disc_info.get('codigo') or disc_nome[:3]
    ano_letivo = turma_info.get('ano_letivo') or '2026'
    turma_nome = turma_info.get('nome') or 'Turma'
    grau_ano = turma_info.get('grau_ano') or ''
    turno = turma_info.get('turno') or 'MANHÃ'
    sala = turma_info.get('sala') or '-'
    ef_h = ef_info.get('h', 0)
    ef_m = ef_info.get('m', 0)
    ef_tot = ef_info.get('total', len(alunos))
    prof_nome = f"{prof_info.get('nome') or ''} {prof_info.get('apelido') or ''}".strip() or 'Professor'
    prof_tel = prof_info.get('telefone') or '-'
    dt_nome = dt_info.get('nome') or '-'

    # 1. Cabeçalho Institucional Oficial
    elements.extend(gerar_cabecalho_mec(styles, esc_nome, prov, dist, compacto=True, escola=escola_info))

    style_title = ParagraphStyle('CadTitle', parent=styles['Normal'], alignment=1, fontSize=10.5, leading=13, fontName='Times-Bold')
    style_meta = ParagraphStyle('CadMeta', parent=styles['Normal'], alignment=1, fontSize=8.0, leading=10, fontName='Times-Roman')
    elements.append(Paragraph(f"CADERNETA DE AVALIAÇÃO CONTÍNUA DO PROFESSOR — DISCIPLINA: {disc_nome} ({disc_cod})", style_title))
    elements.append(Paragraph(
        f"<b>Ano Lectivo:</b> {ano_letivo} | <b>Classe:</b> {grau_ano} | <b>Turma:</b> {turma_nome} | <b>Turno:</b> {turno} | <b>Sala:</b> {sala} | "
        f"<b>Efectivo:</b> H={ef_h}, M={ef_m}, HM={ef_tot} | <b>Docente:</b> {prof_nome} ({prof_tel}) | <b>Director de Turma:</b> {dt_nome}",
        style_meta
    ))
    elements.append(Spacer(1, 0.18 * cm))

    # 2. Tabela da Caderneta (28 colunas: Nº, Nome Completo, Gén, 3x8 colunas trimestrais, MFD)
    row_top = [
        'Nº', 'Nome Completo do Aluno', 'Gén',
        'Iº TRIMESTRE', '', '', '', '', '', '', '',
        'IIº TRIMESTRE', '', '', '', '', '', '', '',
        'IIIº TRIMESTRE', '', '', '', '', '', '', '',
        'MFD', 'FALTAS', '', '', ''
    ]
    row_sub = [
        '', '', '',
        '1ªA', '2ªA', '3ªA', 'MAP', 'MAS', 'AT', 'MT', 'Cp',
        '1ªA', '2ªA', '3ªA', 'MAP', 'MAS', 'AT', 'MT', 'Cp',
        '1ªA', '2ªA', '3ªA', 'MAP', 'MAS', 'AT', 'MT', 'Cp',
        '', '1ºT', '2ºT', '3ºT', 'Tot'
    ]
    data_table = [row_top, row_sub]

    # Mesmas regras do ecrã: valores <= 0 aparecem como '-'; MT e MFD arredondados ao inteiro
    def fmt_n(val):
        if val is None or val == '' or val == '-':
            return '-'
        try:
            f = float(val)
            if f <= 0:
                return '-'
            return str(round(f, 1) if f % 1 != 0 else int(f))
        except (ValueError, TypeError):
            return str(val)

    def fmt_m(val):
        r = fmt_n(val)
        if r == '-':
            return r
        try:
            return str(int(float(val) + 0.5))
        except (ValueError, TypeError):
            return r

    style_nome = _estilo_denso('CadAlNome', fontName='Times-Roman', fontSize=10, leading=12, alignment=0)
    for idx, al in enumerate(alunos, start=1):
        t1 = al.get('t1') or {}
        t2 = al.get('t2') or {}
        t3 = al.get('t3') or {}
        nome_c = al.get('nomeCompleto') or obter_nome_completo_aluno(al)
        r = [
            str(al.get('numero') or idx),
            Paragraph(nome_c, style_nome),
            str(al.get('genero') or 'M'),
            fmt_n(t1.get('t1')), fmt_n(t1.get('t2')), fmt_n(t1.get('t3')), fmt_n(t1.get('map')), fmt_n(t1.get('mas')), fmt_n(t1.get('at')), fmt_m(t1.get('mt')), str(t1.get('comportamento') or '-'),
            fmt_n(t2.get('t1')), fmt_n(t2.get('t2')), fmt_n(t2.get('t3')), fmt_n(t2.get('map')), fmt_n(t2.get('mas')), fmt_n(t2.get('at')), fmt_m(t2.get('mt')), str(t2.get('comportamento') or '-'),
            fmt_n(t3.get('t1')), fmt_n(t3.get('t2')), fmt_n(t3.get('t3')), fmt_n(t3.get('map')), fmt_n(t3.get('mas')), fmt_n(t3.get('at')), fmt_m(t3.get('mt')), str(t3.get('comportamento') or '-'),
            fmt_m(al.get('mfd')),
            str(t1.get('faltas') or 0), str(t2.get('faltas') or 0), str(t3.get('faltas') or 0),
            str(al.get('faltas_total') or 0)
        ]
        data_table.append(r)

    # Linhas de Parâmetros Estatísticos Oficiais Conforme Modelo Padronizado (Foto Oficial)
    stat_cols = [
        't1_t1', 't1_t2', 't1_t3', 't1_map', 't1_mas', 't1_at', 't1_mt', None,
        't2_t1', 't2_t2', 't2_t3', 't2_map', 't2_mas', 't2_at', 't2_mt', None,
        't3_t1', 't3_t2', 't3_t3', 't3_map', 't3_mas', 't3_at', 't3_mt', None,
        'mfd', None, None, None, None
    ]

    stat_rows_start = len(data_table)

    st_param_title = _estilo_denso('StatParamTitle', fontName='Times-Bold', fontSize=10, leading=12, alignment=0, textColor=colors.HexColor('#0f172a'))
    st_stat_lbl_dark = _estilo_denso('StatLblDark', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=0, textColor=colors.HexColor('#0f172a'))
    st_stat_lbl_green = _estilo_denso('StatLblGreen', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=0, textColor=colors.HexColor('#059669'))
    st_stat_lbl_red = _estilo_denso('StatLblRed', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=0, textColor=colors.HexColor('#dc2626'))

    st_stat_gen_dark = _estilo_denso('StatGenDark', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#0f172a'))
    st_stat_gen_dark_bold = _estilo_denso('StatGenDarkB', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#0f172a'))
    st_stat_gen_green = _estilo_denso('StatGenGreen', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#059669'))
    st_stat_gen_green_bold = _estilo_denso('StatGenGreenB', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#059669'))
    st_stat_gen_red = _estilo_denso('StatGenRed', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#dc2626'))
    st_stat_gen_red_bold = _estilo_denso('StatGenRedB', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#dc2626'))

    st_val_dark = _estilo_denso('StatValDark', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#0f172a'))
    st_val_dark_bold = _estilo_denso('StatValDarkB', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#0f172a'))
    st_val_green = _estilo_denso('StatValGreen', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#059669'))
    st_val_green_bold = _estilo_denso('StatValGreenB', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#059669'))
    st_val_red = _estilo_denso('StatValRed', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#dc2626'))
    st_val_red_bold = _estilo_denso('StatValRedB', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.HexColor('#dc2626'))

    def _val_cad(col_k, getter, default='-'):
        if not col_k or col_k not in estatisticas:
            return default
        col_st = estatisticas[col_k]
        if (col_st.get('avaliados') or {}).get('total', 0) == 0:
            return default
        return getter(col_st)

    # 1. Linha: Parametro estatistico
    row_param = [Paragraph('Parametro estatistico', st_param_title)] + [''] * 31
    r_param_idx = len(data_table)
    data_table.append(row_param)

    # 2. Avaliados (M, F, M+F)
    r_av_idx = len(data_table)
    row_av_m = [Paragraph('Avaliados', st_stat_lbl_dark), '', Paragraph('M', st_stat_gen_dark)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('avaliados') or {}).get('h', 0))), st_val_dark) for k in stat_cols
    ]
    row_av_f = ['', '', Paragraph('F', st_stat_gen_dark)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('avaliados') or {}).get('m', 0))), st_val_dark) for k in stat_cols
    ]
    row_av_mf = ['', '', Paragraph('M+F', st_stat_gen_dark_bold)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('avaliados') or {}).get('total', 0))), st_val_dark_bold) for k in stat_cols
    ]
    data_table.extend([row_av_m, row_av_f, row_av_mf])

    # 3. Positivos (M, F, M+F)
    r_pos_idx = len(data_table)
    row_pos_m = [Paragraph('Positivos', st_stat_lbl_green), '', Paragraph('M', st_stat_gen_green)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('positivas') or {}).get('h', 0))), st_val_green) for k in stat_cols
    ]
    row_pos_f = ['', '', Paragraph('F', st_stat_gen_green)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('positivas') or {}).get('m', 0))), st_val_green) for k in stat_cols
    ]
    row_pos_mf = ['', '', Paragraph('M+F', st_stat_gen_green_bold)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('positivas') or {}).get('total', 0))), st_val_green_bold) for k in stat_cols
    ]
    data_table.extend([row_pos_m, row_pos_f, row_pos_mf])

    # 4. % Positivos (M, F, M+F)
    r_pct_pos_idx = len(data_table)
    row_pct_pos_m = [Paragraph('% Positivos', st_stat_lbl_green), '', Paragraph('M', st_stat_gen_green)] + [
        Paragraph(str(_val_cad(k, lambda s: f"{(s.get('positivas') or {}).get('pctH', 0)}%")), st_val_green) for k in stat_cols
    ]
    row_pct_pos_f = ['', '', Paragraph('F', st_stat_gen_green)] + [
        Paragraph(str(_val_cad(k, lambda s: f"{(s.get('positivas') or {}).get('pctM', 0)}%")), st_val_green) for k in stat_cols
    ]
    row_pct_pos_mf = ['', '', Paragraph('M+F', st_stat_gen_green_bold)] + [
        Paragraph(str(_val_cad(k, lambda s: f"{(s.get('positivas') or {}).get('pct', 0)}%")), st_val_green_bold) for k in stat_cols
    ]
    data_table.extend([row_pct_pos_m, row_pct_pos_f, row_pct_pos_mf])

    # 5. Negativos (M, F, M+F)
    r_neg_idx = len(data_table)
    row_neg_m = [Paragraph('Negativos', st_stat_lbl_red), '', Paragraph('M', st_stat_gen_red)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('negativas') or {}).get('h', 0))), st_val_red) for k in stat_cols
    ]
    row_neg_f = ['', '', Paragraph('F', st_stat_gen_red)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('negativas') or {}).get('m', 0))), st_val_red) for k in stat_cols
    ]
    row_neg_mf = ['', '', Paragraph('M+F', st_stat_gen_red_bold)] + [
        Paragraph(str(_val_cad(k, lambda s: (s.get('negativas') or {}).get('total', 0))), st_val_red_bold) for k in stat_cols
    ]
    data_table.extend([row_neg_m, row_neg_f, row_neg_mf])

    # 6. % Negativos (M, F, M+F)
    r_pct_neg_idx = len(data_table)
    row_pct_neg_m = [Paragraph('% Negativos', st_stat_lbl_red), '', Paragraph('M', st_stat_gen_red)] + [
        Paragraph(str(_val_cad(k, lambda s: f"{(s.get('negativas') or {}).get('pctH', 0)}%")), st_val_red) for k in stat_cols
    ]
    row_pct_neg_f = ['', '', Paragraph('F', st_stat_gen_red)] + [
        Paragraph(str(_val_cad(k, lambda s: f"{(s.get('negativas') or {}).get('pctM', 0)}%")), st_val_red) for k in stat_cols
    ]
    row_pct_neg_mf = ['', '', Paragraph('M+F', st_stat_gen_red_bold)] + [
        Paragraph(str(_val_cad(k, lambda s: f"{(s.get('negativas') or {}).get('pct', 0)}%")), st_val_red_bold) for k in stat_cols
    ]
    data_table.extend([row_pct_neg_m, row_pct_neg_f, row_pct_neg_mf])

    # 7. Faixas Oficiais (0 a 9,4 | 9,5 a 13,4 | 13,5 a 16,4 | 16,5 a 18,4 | 18,5 a 20)
    faixas_defs = [
        ('0 a 9,4', 'f0_94'),
        ('9,5 a 13,4', 'f95_134'),
        ('13,5 a 16,4', 'f135_164'),
        ('16,5 a 18,4', 'f165_184'),
        ('18,5 a 20', 'f185_20'),
    ]
    r_faixas_start = len(data_table)
    for f_lbl, f_prop in faixas_defs:
        r_f = [Paragraph(f_lbl, st_stat_lbl_dark), '', ''] + [
            Paragraph(str(_val_cad(k, lambda s: ((s.get('faixas') or {}).get(f_prop) or {}).get('total', 0))), st_val_dark_bold) for k in stat_cols
        ]
        data_table.append(r_f)

    # 8. Média da Coluna
    r_media_idx = len(data_table)
    row_med = [Paragraph('Média da Coluna', st_stat_lbl_dark), '', ''] + [
        Paragraph(str(_val_cad(k, lambda s: s.get('media', 0))), st_val_dark_bold) for k in stat_cols
    ]
    data_table.append(row_med)

    col_widths = [0.7 * cm, 3.4 * cm, 1.1 * cm] + ([0.8 * cm] * 24) + [0.95 * cm] + ([0.8 * cm] * 4)
    t_cad = Table(data_table, colWidths=col_widths, repeatRows=2)
    t_styles = [
        ('BACKGROUND', (0, 0), (-1, 1), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('TEXTCOLOR', (0, 0), (-1, 1), colors.white),
        ('FONTNAME', (0, 0), (-1, 1), 'Times-Bold'),
        ('FONTNAME', (0, 2), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('LEADING', (0, 0), (-1, -1), 12),
        ('FONTSIZE', (0, 0), (-1, 1), 8.5),
        ('LEADING', (0, 0), (-1, 1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('ALIGN', (1, 2), (1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#94a3b8')),
        ('TOPPADDING', (0, 0), (-1, -1), 2.6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.6),
        ('LEFTPADDING', (0, 0), (-1, -1), 1.2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 1.2),
        ('SPAN', (0, 0), (0, 1)),
        ('SPAN', (1, 0), (1, 1)),
        ('SPAN', (2, 0), (2, 1)),
        ('SPAN', (3, 0), (10, 0)),
        ('SPAN', (11, 0), (18, 0)),
        ('SPAN', (19, 0), (26, 0)),
        ('SPAN', (27, 0), (27, 1)),
        ('SPAN', (28, 0), (31, 0)),
    ]
    # Destacar colunas MT (9, 17, 25) e MFD (27) nas linhas de alunos
    for col_mt in (9, 17, 25, 27):
        t_styles.append(('BACKGROUND', (col_mt, 2), (col_mt, stat_rows_start - 1), colors.HexColor('#f8fafc')))
        t_styles.append(('FONTNAME', (col_mt, 2), (col_mt, stat_rows_start - 1), 'Times-Bold'))

    # Notas negativas (< 9,5) a vermelho nas linhas dos alunos, como no ecrã
    for r_i in range(2, stat_rows_start):
        for c_i in range(3, 28):
            if c_i in (10, 18, 26):  # colunas Cp (comportamento)
                continue
            try:
                if float(data_table[r_i][c_i]) < limite_positiva():
                    t_styles.append(('TEXTCOLOR', (c_i, r_i), (c_i, r_i), colors.HexColor('#dc2626')))
            except (ValueError, TypeError):
                pass

    # Estilização das Linhas Estatísticas Oficiais
    t_styles.extend([
        # Linha Parametro estatistico
        ('SPAN', (0, r_param_idx), (-1, r_param_idx)),
        ('BACKGROUND', (0, r_param_idx), (-1, r_param_idx), colors.HexColor('#e2e8f0')),
        ('ALIGN', (0, r_param_idx), (-1, r_param_idx), 'LEFT'),
        ('LEFTPADDING', (0, r_param_idx), (-1, r_param_idx), 4),
        ('FONTNAME', (0, r_param_idx), (-1, r_param_idx), 'Times-Bold'),

        # Spans dos Blocos
        ('SPAN', (0, r_av_idx), (1, r_av_idx + 2)),
        ('BACKGROUND', (0, r_av_idx + 2), (-1, r_av_idx + 2), colors.HexColor('#e5e7eb')),

        ('SPAN', (0, r_pos_idx), (1, r_pos_idx + 2)),
        ('BACKGROUND', (0, r_pos_idx + 2), (-1, r_pos_idx + 2), colors.HexColor('#d1fae5')),

        ('SPAN', (0, r_pct_pos_idx), (1, r_pct_pos_idx + 2)),
        ('BACKGROUND', (0, r_pct_pos_idx + 2), (-1, r_pct_pos_idx + 2), colors.HexColor('#d1fae5')),

        ('SPAN', (0, r_neg_idx), (1, r_neg_idx + 2)),
        ('BACKGROUND', (0, r_neg_idx + 2), (-1, r_neg_idx + 2), colors.HexColor('#fee2e2')),

        ('SPAN', (0, r_pct_neg_idx), (1, r_pct_neg_idx + 2)),
        ('BACKGROUND', (0, r_pct_neg_idx + 2), (-1, r_pct_neg_idx + 2), colors.HexColor('#fee2e2')),

        # Média da Coluna
        ('SPAN', (0, r_media_idx), (2, r_media_idx)),
        ('BACKGROUND', (0, r_media_idx), (-1, r_media_idx), colors.HexColor('#dbeafe')),
    ])

    for r_f_idx in range(r_faixas_start, r_media_idx):
        t_styles.append(('SPAN', (0, r_f_idx), (2, r_f_idx)))
        t_styles.append(('ALIGN', (0, r_f_idx), (0, r_f_idx), 'LEFT'))
        t_styles.append(('LEFTPADDING', (0, r_f_idx), (0, r_f_idx), 4))

    t_styles.append(('ALIGN', (0, r_media_idx), (0, r_media_idx), 'LEFT'))
    t_styles.append(('LEFTPADDING', (0, r_media_idx), (0, r_media_idx), 4))

    # Padding compacto e grid para todas as linhas estatísticas
    t_styles.append(('VALIGN', (0, stat_rows_start), (-1, len(data_table) - 1), 'MIDDLE'))
    t_styles.append(('TOPPADDING', (0, stat_rows_start), (-1, len(data_table) - 1), 1.4))
    t_styles.append(('BOTTOMPADDING', (0, stat_rows_start), (-1, len(data_table) - 1), 1.4))
    t_styles.append(('GRID', (0, stat_rows_start), (-1, len(data_table) - 1), 0.4, colors.HexColor('#94a3b8')))

    for _c in (2, 10, 18, 26):
        t_styles.append(('LINEAFTER', (_c, 0), (_c, -1), 1.3, colors.HexColor('#1e3a8a')))
    t_styles.append(('LINEBELOW', (0, 1), (-1, 1), 1.3, colors.HexColor('#c9a227')))
    for _r in (r_param_idx, r_av_idx, r_pos_idx, r_pct_pos_idx, r_neg_idx, r_pct_neg_idx, r_faixas_start, r_media_idx):
        t_styles.append(('LINEABOVE', (0, _r), (-1, _r), 1.3, colors.HexColor('#1e3a8a')))
    t_styles.append(('BOX', (0, 0), (-1, -1), 1.4, colors.HexColor('#1e3a8a')))
    t_cad.setStyle(TableStyle(t_styles))
    elements.append(t_cad)
    elements.append(Spacer(1, 0.4 * cm))

    # Assinaturas
    sig_data = [
        ["O Docente da Disciplina", "O Director de Turma", "O Director Adjunto Pedagógico"],
        ["\n__________________________________", "\n__________________________________", "\n__________________________________"],
        [prof_nome, dt_nome, "Assinatura e Carimbo"]
    ]
    t_sig = Table(sig_data, colWidths=[9.1 * cm, 9.1 * cm, 9.1 * cm])
    t_sig.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 10.0),
    ]))
    elements.append(KeepTogether(t_sig))

    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()


# ==================== 9. EMISSÃO EM LOTE DA TURMA (PDF) ====================

def construir_elementos_mapa_lote(turma, escola, tipo_documento, alunos_documentos, orientacao='portrait'):
    styles = getSampleStyleSheet()
    elements = []

    esc_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    esc_prov = _obter_campo_escola(escola, 'provincia', 'Inhambane')
    esc_dist = _obter_campo_escola(escola, 'distrito', 'Massinga')
    elements.extend(gerar_cabecalho_mec(styles, esc_nome, esc_prov, esc_dist, escola=escola))

    style_title = ParagraphStyle('LoteTitle', parent=styles['Normal'], alignment=1, fontSize=12, leading=15, fontName='Times-Bold')
    style_sub = ParagraphStyle('LoteSub', parent=styles['Normal'], alignment=1, fontSize=9.5, leading=12, fontName='Times-Roman')
    tipo_lbl = "BOLETINS DE APROVEITAMENTO" if tipo_documento == 'BOLETIM' else ("DECLARAÇÕES COM NOTAS" if tipo_documento == 'DECLARACAO' else ("CERTIFICADOS DE HABILITAÇÕES" if tipo_documento == 'CERTIFICADO' else ("FICHAS BIOGRÁFICAS" if tipo_documento == 'FICHA' else ("RECIBOS DE PAGAMENTO" if tipo_documento == 'RECIBO' else tipo_documento.upper()))))
    elements.append(Paragraph(f"MAPA OFICIAL DE EMISSÃO EM LOTE — {tipo_lbl}", style_title))
    ano_doc = turma.ano_letivo or getattr(escola, 'ano_letivo_ativo', '2026')
    elements.append(Paragraph(
        f"<b>Turma:</b> {turma.nome} ({turma.grau_ano}) | <b>Ano Lectivo:</b> {ano_doc} | "
        f"<b>Total de Alunos Emitidos:</b> {len(alunos_documentos)}",
        style_sub
    ))
    elements.append(Spacer(1, 0.35 * cm))

    e_recibo = str(tipo_documento).upper() == 'RECIBO'
    col4 = 'Nº do Recibo' if e_recibo else 'Média Global'
    col5 = 'Estado do Pagamento' if e_recibo else 'Situação Pedagógica'
    headers = [
        Paragraph('<b>Nº</b>', ParagraphStyle('LH1', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.white)),
        Paragraph('<b>Nome Completo do Aluno</b>', ParagraphStyle('LH2', fontName='Times-Bold', fontSize=8.5, textColor=colors.white)),
        Paragraph('<b>Matrícula</b>', ParagraphStyle('LH3', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.white)),
        Paragraph(f'<b>{col4}</b>', ParagraphStyle('LH4', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.white)),
        Paragraph(f'<b>{col5}</b>', ParagraphStyle('LH5', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.white)),
    ]
    data_rows = [headers]
    s_c = ParagraphStyle('LC', fontName='Times-Roman', fontSize=8.5, alignment=1)
    s_l = ParagraphStyle('LL', fontName='Times-Roman', fontSize=8.5, alignment=0)
    s_b = ParagraphStyle('LB', fontName='Times-Bold', fontSize=8.5, alignment=1)
    s_sit_apr = ParagraphStyle('LSApr', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.HexColor('#166534'))
    s_sit_rep = ParagraphStyle('LSRep', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.HexColor('#dc2626'))
    s_sit_pen = ParagraphStyle('LSPen', fontName='Times-Bold', fontSize=8.5, alignment=1, textColor=colors.HexColor('#b45309'))

    def _sanitizar_texto_situacao(sit_val):
        if isinstance(sit_val, dict):
            return str(sit_val.get('resultado') or sit_val.get('situacao') or sit_val.get('siglaResultado') or sit_val.get('motivo') or 'Pendente').strip()
        if sit_val is None:
            return 'Pendente'
        return str(sit_val).strip()

    def _sanitizar_texto_media(med_val):
        if isinstance(med_val, dict):
            return str(med_val.get('mediaGeral') or med_val.get('mediaGlobal') or '-').strip()
        if med_val is None:
            return '-'
        return str(med_val).strip()

    for idx, doc_item in enumerate(alunos_documentos, start=1):
        al_info = doc_item.get('aluno') or {}
        nome = al_info.get('nomeCompleto') or al_info.get('nome') or 'Aluno'
        mat = al_info.get('matricula') or '-'
        if e_recibo:
            med = str(doc_item.get('reciboNumero') or '-')
        else:
            med = _sanitizar_texto_media(doc_item.get('mediaGlobal') or doc_item.get('mediaGeral'))
        sit = _sanitizar_texto_situacao(doc_item.get('situacaoGlobal') or doc_item.get('resultadoFinal'))

        sit_lower = sit.lower()
        if any(w in sit_lower for w in ('rep', 'não ap', 'nao ap', 'não pago', 'exc')):
            s_sit = s_sit_rep
        elif 'pend' in sit_lower:
            s_sit = s_sit_pen
        else:
            s_sit = s_sit_apr

        data_rows.append([
            Paragraph(str(idx), s_c),
            Paragraph(str(nome), s_l),
            Paragraph(str(mat), s_c),
            Paragraph(str(med), s_b),
            Paragraph(str(sit), s_sit),
        ])

    t = Table(data_rows, colWidths=[1.2 * cm, 7.6 * cm, 3.4 * cm, 2.8 * cm, 3.6 * cm], repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), identidade_visual.cor_titulo(colors.HexColor('#1e3a8a'))),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 0.4 * cm))

    # Assinaturas da Direcção
    sig_mapa = [
        ["__________________________________", "__________________________________"],
        ["O Director de Turma", "O Director da Escola"],
        ["", getattr(escola, 'director_nome', 'A Direcção')]
    ]
    t_sig_mapa = Table(sig_mapa, colWidths=[9.0 * cm, 9.0 * cm])
    t_sig_mapa.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
        ('FONTSIZE', (0, 0), (-1, -1), 9.0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    elements.append(KeepTogether(t_sig_mapa))
    return elements


@documento('lista', por_argumento='tipo_documento')
def gerar_lote_mapa_pdf(turma, escola, tipo_documento, alunos_documentos, orientacao='portrait') -> bytes:
    """Gera apenas o Mapa / Relação Nominal Oficial de Emissão em Lote (1 Página)."""
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='portrait')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    elements = construir_elementos_mapa_lote(turma, escola, tipo_documento, alunos_documentos, orientacao=orientacao)
    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()


def gerar_documento_individual_pdf(tipo, doc_item, escola, ano_doc, orientacao='portrait') -> bytes:
    """Gera o documento individual avulso em PDF para um aluno."""
    aluno_obj = doc_item.get('_aluno_obj')
    notas_disc = doc_item.get('disciplinas') or doc_item.get('_dados_disc') or []
    media_glob = doc_item.get('mediaGlobal') or doc_item.get('mediaGeral')
    media_pdf = media_glob if media_glob != '-' else None

    if tipo == 'DECLARACAO':
        return gerar_declaracao_pdf(
            aluno=aluno_obj,
            escola=escola,
            ano_letivo=ano_doc,
            notas_disciplinas=notas_disc,
            media_global=media_pdf,
            director_nome=getattr(escola, 'director_nome', None),
            orientacao=orientacao
        )
    elif tipo == 'CERTIFICADO':
        return gerar_certificado_pdf(
            aluno=aluno_obj,
            escola=escola,
            ano_letivo=doc_item.get('anoConclusao') or ano_doc,
            notas_disciplinas=notas_disc,
            media_global=media_pdf,
            codigo_autenticidade=doc_item.get('codigoAutenticidade') or _codigo_cert_registado(escola, aluno_obj),
            orientacao=orientacao
        )
    elif tipo == 'FICHA':
        return gerar_ficha_pdf(
            aluno=aluno_obj,
            escola=escola,
            orientacao=orientacao
        )
    elif tipo == 'RECIBO':
        # Recibo de propina: só o recibo do pagamento real; nunca o boletim escolar.
        pag_obj = doc_item.get('_pagamento_obj')
        if not pag_obj:
            raise ValueError('Recibo sem pagamento registado: nada a emitir.')
        return gerar_recibo_pdf(pagamento=pag_obj, escola=escola, orientacao=orientacao)
    else: # BOLETIM
        return gerar_boletim_pdf(
            aluno=aluno_obj,
            escola=escola,
            ano_letivo=ano_doc,
            notas_disciplinas=notas_disc,
            orientacao=orientacao
        )


@documento('lista', por_argumento='tipo_documento')
def gerar_lote_pdf(turma, escola, tipo_documento, alunos_documentos, orientacao='portrait') -> bytes:
    """
    Gera o pacote completo de Emissão em Lote da Turma em PDF:
    - Página 1: Mapa Oficial de Emissão em Lote (Relação Nominal dos Emitidos).
    - Páginas 2..N: Todos os próprios documentos oficiais de cada aluno com quebra de página automática.
    """
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina(orientacao, padrao='portrait')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.0 * cm,
        bottomMargin=1.0 * cm
    )
    elements = []

    # 1. PÁGINA 1: LISTA / MAPA OFICIAL DE EMISSÃO EM LOTE
    elements.extend(construir_elementos_mapa_lote(turma, escola, tipo_documento, alunos_documentos, orientacao=orientacao))

    # 2. SEGUIDO DOS PRÓPRIOS DOCUMENTOS INDIVIDUAIS DE CADA ALUNO
    ano_doc = turma.ano_letivo or getattr(escola, 'ano_letivo_ativo', '2026')
    for doc_item in alunos_documentos:
        elements.append(PageBreak())
        aluno_obj = doc_item.get('_aluno_obj')
        notas_disc = doc_item.get('disciplinas') or doc_item.get('_dados_disc') or []
        media_glob = doc_item.get('mediaGlobal') or doc_item.get('mediaGeral')
        media_pdf = media_glob if media_glob != '-' else None

        if tipo_documento == 'DECLARACAO':
            elem_aluno = construir_elementos_declaracao(
                aluno=aluno_obj,
                escola=escola,
                ano_letivo=ano_doc,
                notas_disciplinas=notas_disc,
                media_global=media_pdf,
                director_nome=getattr(escola, 'director_nome', None),
                orientacao=orientacao
            )
        elif tipo_documento == 'CERTIFICADO':
            elem_aluno = construir_elementos_certificado(
                aluno=aluno_obj,
                escola=escola,
                ano_letivo=doc_item.get('anoConclusao') or ano_doc,
                notas_disciplinas=notas_disc,
                media_global=media_pdf,
                codigo_autenticidade=doc_item.get('codigoAutenticidade') or _codigo_cert_registado(escola, aluno_obj),
                orientacao=orientacao
            )
        elif tipo_documento == 'FICHA':
            elem_aluno = construir_elementos_ficha(
                aluno=aluno_obj,
                escola=escola,
                orientacao=orientacao
            )
        elif tipo_documento == 'RECIBO':
            # Recibo de propina: só recibos de pagamentos reais; nunca o boletim escolar.
            pag_obj = doc_item.get('_pagamento_obj')
            if not pag_obj:
                elements.pop()  # retira a quebra de página deste aluno sem pagamento
                continue
            elem_aluno = elementos_recibo_numa_pagina(pag_obj, escola, orientacao=orientacao)
        else: # BOLETIM padrão
            elem_aluno = construir_elementos_boletim(
                aluno=aluno_obj,
                escola=escola,
                ano_letivo=ano_doc,
                notas_disciplinas=notas_disc,
                orientacao=orientacao
            )
        elements.extend(elem_aluno)

    doc.build(
        elements,
        onFirstPage=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola),
        onLaterPages=lambda c, d: desenhar_moldura_e_marca_dagua(c, d, 'simples', True, escola=escola)
    )
    buffer.seek(0)
    return buffer.getvalue()


@documento('ficha', por_argumento='tipo')
def gerar_amostra_identidade_pdf(escola, tipo, rotulo) -> bytes:
    """
    Amostra do cabeçalho e da marca de água que um tipo de documento recebe nesta escola.
    Não tem alunos nem valores (nada fictício) e não é um documento oficial.
    """
    buffer = io.BytesIO()
    horizontal = tipo in ('pauta', 'caderneta', 'estatistica')
    doc = SimpleDocTemplate(
        buffer,
        pagesize=obter_tamanho_pagina('landscape' if horizontal else 'portrait'),
        rightMargin=1.5 * cm, leftMargin=1.5 * cm, topMargin=1.2 * cm, bottomMargin=1.2 * cm,
        title=f'Amostra - {rotulo}'
    )
    styles = getSampleStyleSheet()
    centrado = ParagraphStyle('AmostraCentro', parent=styles['Normal'], alignment=1, fontName='Times-Roman')
    titulo = ParagraphStyle('AmostraTitulo', parent=centrado, fontName='Times-Bold')
    elements = gerar_cabecalho_mec(styles, escola.nome, escola.provincia, escola.distrito, escola=escola)
    elements += [
        Spacer(1, 1.0 * cm),
        Paragraph(f'AMOSTRA — {rotulo.upper()}', titulo),
        Spacer(1, 0.4 * cm),
        Paragraph('Serve apenas para ver o logótipo do cabeçalho, a marca de água e a cor do título. Não é um documento oficial.', centrado),
        Spacer(1, 0.6 * cm),
    ]
    barra = Table([[Paragraph('TÍTULO DO DOCUMENTO', ParagraphStyle('AmostraBarra', parent=centrado, fontName='Times-Bold',
                                                                   textColor=colors.white))]], colWidths=[doc.width * 0.5], hAlign='CENTER')
    barra.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), identidade_visual.cor_titulo(colors.HexColor(identidade_visual.cor_padrao(tipo)))),
                               ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    elements.append(barra)
    # Só os documentos que desenham a marca de água sozinhos têm moldura; nos restantes a marca é sobreposta se pedida.
    if tipo in identidade_visual.MARCA_NATIVA:
        moldura = 'dupla' if tipo == 'certificado' else 'simples'
        desenhar = lambda c, d: desenhar_moldura_e_marca_dagua(c, d, moldura, True, escola=escola)
        doc.build(elements, onFirstPage=desenhar, onLaterPages=desenhar)
    else:
        doc.build(elements)
    return buffer.getvalue()
