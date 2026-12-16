"""Guias de Marcha da Secretaria (férias, transferência, orientação, missão de serviço, ...) em PDF.

Cada página A4 leva 1, 2, 3, 4 ou 6 guias, com tracejado de corte entre elas. A única assinatura é a da Chefe da
Secretaria; com carimbo, este é desenhado junto dessa assinatura em cada guia.
É um formulário desenhado no canvas (docs/REGRAS_EXCEL_E_PDF.md, regra 7): Times New Roman, texto ajustado para
caber no espaço de cada guia e nada sobreposto.
"""
import datetime
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph

from .pdf_service import (
    DocumentoSemLogoError, _estilo_denso, _obter_campo_escola, formatar_data_extenso_pt, resolver_logo_documento_escola,
)

NAVY = colors.HexColor('#1e3a8a')

# Guias por página -> (colunas, linhas, maior corpo de letra, escala do carimbo)
DISPOSICOES = {
    1: (1, 1, 12.0, 0.8),
    2: (1, 2, 11.0, 0.65),
    3: (1, 3, 10.0, 0.52),
    4: (2, 2, 10.0, 0.45),
    6: (2, 3, 8.5, 0.4),
}
CORPO_MINIMO = 7.0

# chave -> (nome, finalidade por omissão, rótulo da segunda data)
TIPOS = {
    'FERIAS': ('Férias', 'gozar as férias anuais', 'Data de regresso'),
    'TRANSFERENCIA': ('Transferência', 'apresentar-se por motivo de transferência', 'Apresentar-se até'),
    'ORIENTACAO': ('Orientação', 'participar numa sessão de orientação', 'Data de regresso'),
    'SERVICO': ('Missão de serviço', 'cumprir uma missão de serviço', 'Data de regresso'),
    'FORMACAO': ('Formação / Capacitação', 'participar numa acção de capacitação', 'Data de regresso'),
    'SAUDE': ('Consulta / Junta Médica', 'apresentar-se a uma consulta médica', 'Data de regresso'),
    'LICENCA': ('Licença', 'gozar a licença que lhe foi concedida', 'Data de regresso'),
    'APRESENTACAO': ('Apresentação', 'apresentar-se a essa instituição', 'Data de regresso'),
    'OUTRO': ('Outro motivo', '', 'Data de regresso'),
}

BRANCO_DATA = '____/____/________'
BRANCO = '______________________________'


def _data(v):
    return v.strftime('%d/%m/%Y') if v else BRANCO_DATA


def _tratamento(genero):
    g = str(genero or '').strip().upper()[:1]
    if g == 'M':
        return 'o Sr.', 'portador'
    if g == 'F':
        return 'a Sra.', 'portadora'
    return 'o(a) Sr(a).', 'portador(a)'


def titulo_da_chefe(genero):
    return 'O Chefe da Secretaria' if str(genero or '').strip().upper()[:1] == 'M' else 'A Chefe da Secretaria'


def texto_da_guia(func, dados, escola_nome):
    """Parágrafo principal. Só entra o que está registado na ficha do funcionário."""
    artigo, portador = _tratamento(func.get('genero'))
    partes = [
        f"Marcha desta {escape(escola_nome)} para "
        f"<b>{escape(dados.get('destino') or BRANCO)}</b>, {artigo} <b>{escape(func['nome'])}</b>"
    ]
    if func.get('funcao'):
        partes.append(escape(func['funcao']))
    if func.get('categoria'):
        partes.append(f"categoria {escape(func['categoria'])}")
    if func.get('numero_documento'):
        doc = func.get('tipo_documento') or 'documento de identificação'
        partes.append(f"{portador} de {escape(doc)} n.º {escape(func['numero_documento'])}")
    if func.get('nuit'):
        partes.append(f"NUIT {escape(func['nuit'])}")
    finalidade = (dados.get('finalidade') or '').strip().rstrip('.')
    return ', '.join(partes) + f", a fim de {escape(finalidade or BRANCO)}."


def _blocos(func, dados, escola, corpo):
    """Parágrafos da guia (cabeçalho e texto) para um dado corpo de letra: [(parágrafo, espaço_depois)]."""
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola')
    prov = _obter_campo_escola(escola, 'provincia', '')
    dist = _obter_campo_escola(escola, 'distrito', '')

    def estilo(nome, fonte='Times-Roman', tam=corpo, alinhamento=0, entre=1.3, cor=colors.black):
        return _estilo_denso(nome, fontName=fonte, fontSize=tam, leading=tam * entre, alignment=alinhamento,
                             textColor=cor)

    cab_b = estilo('GmCabB', 'Times-Bold', corpo * 0.85, 1, 1.18)
    cab = estilo('GmCab', tam=corpo * 0.8, alinhamento=1, entre=1.18)
    titulo = estilo('GmTit', 'Times-Bold', corpo * 1.25, 1, 1.25, NAVY)
    sub = estilo('GmSub', 'Times-Bold', corpo, 1, 1.2)
    texto = estilo('GmTxt', alinhamento=4, entre=1.4)
    linha = estilo('GmLin', entre=1.35)

    cabecalho = [(Paragraph('REPÚBLICA DE MOÇAMBIQUE', cab_b), 0),
                 (Paragraph('MINISTÉRIO DA EDUCAÇÃO E CULTURA', cab_b), 0)]
    if prov:
        cabecalho.append((Paragraph(f'DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {escape(prov.upper())}', cab), 0))
    if dist:
        cabecalho.append((Paragraph(
            f'SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {escape(dist.upper())}', cab), 0))
    cabecalho.append((Paragraph(escape(escola_nome.upper()), cab_b), corpo * 0.5))

    numero = dados.get('numero')
    numero_txt = f'{numero:03d}' if numero else '______'
    nome_tipo, _, rotulo_fim = TIPOS[dados['tipo']]
    corpo_guia = [(Paragraph(f"GUIA DE MARCHA N.º {numero_txt}/{dados['data_emissao'].year}", titulo), 0)]
    if dados['tipo'] != 'OUTRO':
        corpo_guia.append((Paragraph(escape(nome_tipo.upper()), sub), corpo * 0.5))
    corpo_guia.append((Paragraph(texto_da_guia(func, dados, escola_nome), texto), corpo * 0.5))
    corpo_guia.append((Paragraph(
        f"Data de partida: <b>{_data(dados.get('data_partida'))}</b>&nbsp;&nbsp;&nbsp; "
        f"{rotulo_fim}: <b>{_data(dados.get('data_regresso'))}</b>", linha), 0))
    if dados.get('transporte'):
        corpo_guia.append((Paragraph(f"Meio de transporte: {escape(dados['transporte'])}", linha), 0))
    if dados.get('observacoes'):
        corpo_guia.append((Paragraph(f"Observações: {escape(dados['observacoes'])}", linha), 0))
    corpo_guia.append((Paragraph('Para constar se passou a presente Guia de Marcha.', linha), corpo * 0.4))
    local = dados.get('local') or dist
    data_txt = formatar_data_extenso_pt(dados['data_emissao'])
    corpo_guia.append((Paragraph(f"{escape(local)}, aos {data_txt}" if local else f"Aos {data_txt}",
                                 estilo('GmData', alinhamento=1)), corpo * 0.5))
    return cabecalho, corpo_guia


def _medir(blocos, largura):
    total = 0
    for p, depois in blocos:
        total += p.wrap(largura, 10000)[1] + depois
    return total


def _altura_assinatura(corpo, escala_carimbo, com_carimbo):
    texto = corpo * 1.3 * 2 + max(corpo * 2.2, 0.8 * cm)   # rótulo + espaço para assinar + nome
    if not com_carimbo:
        return texto
    from apps.certificados.carimbo import DIAMETRO_CM
    return max(texto, DIAMETRO_CM * cm * escala_carimbo + 2)


def _desenhar_blocos(c, blocos, x, topo, largura):
    for p, depois in blocos:
        _, h = p.wrap(largura, 10000)
        p.drawOn(c, x, topo - h)
        topo -= h + depois
    return topo


def _assinatura(c, x, topo, largura, altura, corpo, chefe, carimbo, escala_carimbo):
    """Bloco «A Chefe da Secretaria» (única assinatura), centrado; o carimbo apanha só o início da linha."""
    cx = x + largura / 2
    meio = topo - altura / 2
    bloco = corpo * 1.3 * 2 + max(corpo * 2.2, 0.8 * cm)
    base = meio - bloco / 2
    nome = chefe.get('nome') or ''
    rotulo = titulo_da_chefe(chefe.get('genero'))
    larg_linha = min(largura * 0.6, 6.5 * cm)
    tam_nome = corpo
    while nome and stringWidth(nome, 'Times-Roman', tam_nome) > larg_linha and tam_nome > 5:
        tam_nome -= 0.25
    larg_texto = max(stringWidth(rotulo, 'Times-Bold', corpo), stringWidth(nome, 'Times-Roman', tam_nome))
    y_nome = base + corpo * 0.3
    y_linha = y_nome + corpo * 1.2
    y_rotulo = base + bloco - corpo
    if carimbo:
        from apps.certificados.carimbo import COLUNA_CM, DIAMETRO_CM, desenhar_carimbo
        d = DIAMETRO_CM * cm * escala_carimbo
        coluna = COLUNA_CM * cm * escala_carimbo if carimbo.get('doc') is not None else 0
        # Em guias estreitas a assinatura desloca-se para a direita: o carimbo nunca tapa o rótulo nem o nome
        cx = min(x + largura - larg_linha / 2, max(cx, x + coluna + d + larg_texto / 2 + 2))
        xc = max(x, cx - larg_texto / 2 - 2 - d - coluna)
        desenhar_carimbo(c, xc, meio - d / 2, carimbo['escola'], carimbo['nivel'], carimbo.get('doc'),
                         escala=escala_carimbo)
    c.saveState()
    c.setFillColor(colors.black)
    c.setStrokeColor(colors.black)
    c.setFont('Times-Bold', corpo)
    c.drawCentredString(cx, y_rotulo, rotulo)
    c.setLineWidth(0.6)
    c.line(cx - larg_linha / 2, y_linha, cx + larg_linha / 2, y_linha)
    if nome:
        c.setFont('Times-Roman', tam_nome)
        c.drawCentredString(cx, y_nome, nome)
    c.restoreState()


def _desenhar_guia(c, ret, func, dados, escola, chefe, logo, corpo_max, escala_carimbo, carimbo):
    x, y, w, h = ret
    c.saveState()
    c.setStrokeColor(NAVY)
    c.setLineWidth(0.9)
    c.rect(x, y, w, h)
    c.restoreState()
    folga = 0.45 * cm if h < 12 * cm or w < 12 * cm else 1.2 * cm
    xi, wi, hi = x + folga, w - 2 * folga, h - 2 * folga
    topo = y + h - folga
    # Guias baixas: o emblema vai para o canto superior esquerdo e não gasta altura
    logo_ao_lado = h < 12 * cm
    lado = min(1.5 * cm, w * 0.14) if not logo_ao_lado else min(1.3 * cm, w * 0.11)

    corpo = corpo_max
    while True:
        cabecalho, texto = _blocos(func, dados, escola, corpo)
        larg_cab = wi - (2 * (lado + 4) if logo_ao_lado else 0)
        h_cab = _medir(cabecalho, larg_cab)
        if logo_ao_lado:
            h_cab = max(h_cab, lado)
        else:
            h_cab += lado + 3
        h_ass = _altura_assinatura(corpo, escala_carimbo, bool(carimbo))
        total = h_cab + _medir(texto, wi) + h_ass
        if total <= hi or corpo <= CORPO_MINIMO:
            break
        corpo -= 0.25

    # Texto excepcionalmente longo: reduz tudo proporcionalmente, sem nunca cortar nem sobrepor
    escala = min(1.0, hi / total)
    c.saveState()
    if escala < 1.0:
        c.translate(x + w / 2, topo)
        c.scale(escala, escala)
        c.translate(-(x + w / 2), -topo)
    sobra = max(0.0, hi - total)
    if logo_ao_lado:
        c.drawImage(logo, xi, topo - lado, width=lado, height=lado, mask='auto', preserveAspectRatio=True)
        depois = _desenhar_blocos(c, cabecalho, xi + lado + 4, topo, larg_cab)
        depois = min(depois, topo - lado)
    else:
        c.drawImage(logo, x + (w - lado) / 2, topo - lado, width=lado, height=lado, mask='auto',
                    preserveAspectRatio=True)
        depois = _desenhar_blocos(c, cabecalho, xi, topo - lado - 3, larg_cab)
    depois = _desenhar_blocos(c, texto, xi, depois - min(sobra * 0.2, 1.0 * cm), wi)
    _assinatura(c, xi, depois - min(sobra * 0.45, 4.0 * cm), wi, h_ass, corpo, chefe, carimbo, escala_carimbo)
    c.restoreState()


def gerar_guias_marcha_pdf(escola, funcionarios, dados, chefe, por_pagina=1, carimbo=None) -> bytes:
    """`funcionarios`: dicts (nome, genero, funcao, categoria, tipo_documento, numero_documento, nuit).
    `dados`: tipo, finalidade, destino, datas, transporte, observacoes, local, data_emissao, numero_inicial.
    `chefe`: {'nome', 'genero'}. `carimbo`: {'escola', 'nivel', 'doc'} ou None."""
    colunas, linhas, corpo_max, escala_carimbo = DISPOSICOES[por_pagina]
    logo_bytes, logo, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            'Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. '
            'Aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos.')

    buffer = io.BytesIO()
    largura, altura = A4
    c = rl_canvas.Canvas(buffer, pagesize=A4)
    c.setTitle('Guias de Marcha')
    margem = 0.8 * cm
    cel_w, cel_h = largura / colunas, altura / linhas
    inicial = dados.get('numero_inicial')
    for i, func in enumerate(funcionarios):
        pos = i % por_pagina
        if i and pos == 0:
            c.showPage()
        if pos == 0 and por_pagina > 1:          # tracejado de corte
            c.saveState()
            c.setDash(3, 3)
            c.setStrokeColor(colors.HexColor('#94a3b8'))
            c.setLineWidth(0.5)
            for n in range(1, colunas):
                c.line(n * cel_w, 0, n * cel_w, altura)
            for n in range(1, linhas):
                c.line(0, n * cel_h, largura, n * cel_h)
            c.restoreState()
        col, lin = pos % colunas, pos // colunas
        m = margem if por_pagina == 1 else 0.4 * cm
        ret = (col * cel_w + m, altura - (lin + 1) * cel_h + m, cel_w - 2 * m, cel_h - 2 * m)
        dados_guia = {**dados, 'numero': inicial + i if inicial else None,
                      'data_emissao': dados.get('data_emissao') or datetime.date.today()}
        _desenhar_guia(c, ret, func, dados_guia, escola, chefe, logo, corpo_max, escala_carimbo, carimbo)
    c.showPage()
    c.save()
    return buffer.getvalue()
