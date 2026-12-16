"""Guias de Marcha da Secretaria (férias, transferência, orientação, missão de serviço, ...) em PDF.

Segue o modelo em uso nas escolas: emblema e quatro linhas de cabeçalho, «Guia de Marcha nº___/SIGLA/___/ano»,
«Segue em gozo de licença anual, o senhor (a) ..., funcionário afecto na escola acima, devendo partir em ... e
regressa em ...», data e uma única assinatura, a da Chefe da Secretaria, com a categoria por baixo (=Técnico=).
Cada página A4 leva 1, 2, 3, 4 ou 6 guias, com tracejado de corte entre elas. Com carimbo, este é desenhado sobre
a assinatura de cada guia.
É um formulário desenhado no canvas (docs/REGRAS_EXCEL_E_PDF.md, regra 7): Times New Roman, texto ajustado para
caber no espaço de cada guia.
"""
import datetime
import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph

from .pdf_service import (
    MESES_PT, DocumentoSemLogoError, _estilo_denso, _obter_campo_escola, resolver_logo_documento_escola,
)
from apps.tenants.identidade_visual import documento

# Guias por página -> (colunas, linhas, maior corpo de letra, escala do carimbo)
DISPOSICOES = {
    1: (1, 1, 12.0, 0.75),
    2: (1, 2, 12.0, 0.65),
    3: (1, 3, 11.0, 0.55),
    4: (2, 2, 11.0, 0.55),
    6: (2, 3, 9.5, 0.45),
}
CORPO_MINIMO = 7.0

# chave -> (nome, motivo por omissão («Segue ...»), rótulo da 2.ª data no ecrã, como a 2.ª data se lê na guia)
TIPOS = {
    'FERIAS': ('Férias', 'em gozo de licença anual', 'Data de regresso', 'regressa em'),
    'TRANSFERENCIA': ('Transferência', 'por motivo de transferência', 'Apresentar-se até', 'apresentar-se até'),
    'ORIENTACAO': ('Orientação', 'para uma sessão de orientação', 'Data de regresso', 'regressa em'),
    'SERVICO': ('Missão de serviço', 'em missão de serviço', 'Data de regresso', 'regressa em'),
    'FORMACAO': ('Formação / Capacitação', 'para uma acção de capacitação', 'Data de regresso', 'regressa em'),
    'SAUDE': ('Consulta / Junta Médica', 'para consulta médica', 'Data de regresso', 'regressa em'),
    'LICENCA': ('Licença', 'em gozo de licença', 'Data de regresso', 'regressa em'),
    'APRESENTACAO': ('Apresentação', 'para se apresentar', 'Data de regresso', 'regressa em'),
    'OUTRO': ('Outro motivo', '', 'Data de regresso', 'regressa em'),
}


def sigla_da_escola(nome):
    """«Escola Secundária de Massinga» -> «ESM» (iniciais, sem «de», «da», «e»...; números ficam inteiros)."""
    partes = re.findall(r'[^\W_]+', str(nome or ''))
    ligacoes = {'de', 'da', 'do', 'das', 'dos', 'em'}           # «a», «o», «e» só caem em minúscula («Escola A» fica)
    return ''.join(p if p.isdigit() else p[0].upper() for p in partes
                   if p.lower() not in ligacoes and p not in {'a', 'o', 'e'})


def _data(v):
    return f'<u>{v:%d/%m/%Y}</u>' if v else '____/____/________'


def titulo_da_chefe(genero):
    return 'A Chefe da secretaria' if str(genero or '').strip().upper()[:1] == 'F' else 'O Chefe da secretaria'


def texto_da_guia(func, dados):
    """O parágrafo do modelo; destino só entra quando é indicado."""
    _, motivo_padrao, _, segunda = TIPOS[dados['tipo']]
    motivo = (dados.get('finalidade') or motivo_padrao).strip().rstrip('.,;')
    destino = (dados.get('destino') or '').strip()
    partes = [f'Segue {escape(motivo)}', f"o senhor (a) <b>{escape(func['nome'])}</b>",
              'funcionário afecto na escola acima']
    if destino:
        partes.append(f'com destino a <b>{escape(destino)}</b>')
    ligacao = 'devendo ' if segunda.startswith('apresentar') else ''
    return (', '.join(partes) + f", devendo partir em {_data(dados.get('data_partida'))} e "
            f"{ligacao}{segunda} {_data(dados.get('data_regresso'))}")


def _blocos(func, dados, escola, corpo):
    """(cabeçalho, corpo da guia) como listas [(parágrafo, espaço_depois)] para um dado corpo de letra."""
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola')
    prov = _obter_campo_escola(escola, 'provincia', '')
    dist = _obter_campo_escola(escola, 'distrito', '')

    def estilo(nome, fonte='Times-Roman', alinhamento=0, entre=1.3):
        return _estilo_denso(nome, fontName=fonte, fontSize=corpo, leading=corpo * entre, alignment=alinhamento,
                             textColor=colors.black)

    negrito = estilo('GmCabB', 'Times-Bold', 1, 1.22)
    normal = estilo('GmCab', alinhamento=1, entre=1.22)
    cabecalho = [(Paragraph('República de Moçambique', negrito), 0)]
    if prov:
        cabecalho.append((Paragraph(f'Província de {escape(prov)}', negrito), 0))
    if dist:
        cabecalho.append((Paragraph(f'Governo do Distrito de {escape(dist)}', normal), 0))
    cabecalho.append((Paragraph(escape(escola_nome), negrito), corpo * 0.9))

    ano = dados['ano']
    numero = dados.get('numero')
    sigla = sigla_da_escola(escola_nome)
    referencia = '/'.join(p for p in ('______', escape(sigla), f'{numero:04d}' if numero else '______', str(ano)) if p)
    corpo_guia = [(Paragraph(f'Guia de Marcha nº{referencia}', estilo('GmNum', 'Times-Bold')), corpo * 0.8),
                  (Paragraph(texto_da_guia(func, dados), estilo('GmTxt', alinhamento=4, entre=1.55)), corpo * 0.4)]
    linha = estilo('GmLin')
    if dados.get('transporte'):
        corpo_guia.append((Paragraph(f"Meio de transporte: {escape(dados['transporte'])}", linha), 0))
    if dados.get('observacoes'):
        corpo_guia.append((Paragraph(f"Observações: {escape(dados['observacoes'])}", linha), 0))

    emissao = dados.get('data_emissao')
    quando = (f'{emissao.day:02d} de {MESES_PT.get(emissao.month, emissao.month)} de {ano}' if emissao
              else f'______ de ______________ de {ano}')
    local = dados.get('local') or dist
    corpo_guia.append((Paragraph(f'{escape(local)}, aos {quando}' if local else f'Aos {quando}',
                                 estilo('GmData', alinhamento=1)), corpo * 0.5))
    return cabecalho, corpo_guia


def _medir(blocos, largura):
    return sum(p.wrap(largura, 10000)[1] + depois for p, depois in blocos)


def _altura_texto_assinatura(corpo, chefe):
    linhas = 3 if chefe.get('categoria') else 2            # rótulo, nome e (se houver) =Categoria=
    return corpo * 1.3 * linhas + max(corpo * 2.2, 0.8 * cm)


def _altura_assinatura(corpo, chefe, escala_carimbo, com_carimbo):
    texto = _altura_texto_assinatura(corpo, chefe)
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


def _ajustar_corpo(texto, fonte, corpo, largura):
    while texto and stringWidth(texto, fonte, corpo) > largura and corpo > 5:
        corpo -= 0.25
    return corpo


def _assinatura(c, x, topo, largura, altura, corpo, chefe, carimbo, escala_carimbo):
    """«O Chefe da secretaria», linha, nome e =Categoria=; o carimbo fica sobre a assinatura, como no modelo."""
    cx = x + largura / 2
    meio = topo - altura / 2
    base = meio - _altura_texto_assinatura(corpo, chefe) / 2
    nome = chefe.get('nome') or ''
    categoria = f"={chefe['categoria']}=" if chefe.get('categoria') else ''
    larg_linha = min(largura * 0.7, 8 * cm)
    tam_nome = _ajustar_corpo(nome, 'Times-Roman', corpo, largura)
    y_categoria = base + corpo * 0.3
    y_nome = y_categoria + (corpo * 1.3 if categoria else 0)
    y_linha = y_nome + corpo * 1.2
    y_rotulo = base + _altura_texto_assinatura(corpo, chefe) - corpo

    c.saveState()
    c.setFillColor(colors.black)
    c.setStrokeColor(colors.black)
    c.setFont('Times-Roman', corpo)
    c.drawCentredString(cx, y_rotulo, titulo_da_chefe(chefe.get('genero')))
    c.setLineWidth(0.6)
    c.line(cx - larg_linha / 2, y_linha, cx + larg_linha / 2, y_linha)
    if nome:
        c.setFont('Times-Roman', tam_nome)
        c.drawCentredString(cx, y_nome, nome)
    if categoria:
        c.setFont('Times-Roman', _ajustar_corpo(categoria, 'Times-Roman', corpo, largura))
        c.drawCentredString(cx, y_categoria, categoria)
    c.restoreState()

    if carimbo:                                             # tinta semitransparente por cima da assinatura
        from apps.certificados.carimbo import (
            COLUNA_CM, DIAMETRO_CM, _com_escala, _desenhar_circulo, _desenhar_coluna,
        )
        d = DIAMETRO_CM * cm * escala_carimbo
        _com_escala(c, cx - d / 2, meio - d / 2, escala_carimbo,
                    lambda: _desenhar_circulo(c, 0, 0, carimbo['escola']))
        if carimbo.get('doc') is not None:                  # QR e código ao lado, sem tapar o nome
            coluna = COLUNA_CM * cm * escala_carimbo
            fim_nome = stringWidth(nome, 'Times-Roman', tam_nome) / 2
            xc = max(x, cx - max(d / 2, fim_nome) - coluna - 3)
            _com_escala(c, xc, meio - d / 2, escala_carimbo,
                        lambda: _desenhar_coluna(c, 0, 0, carimbo['nivel'], carimbo['doc']))


def _desenhar_guia(c, ret, func, dados, escola, chefe, logo, corpo_max, escala_carimbo, carimbo):
    x, y, w, h = ret
    folga = 0.45 * cm if h < 12 * cm or w < 12 * cm else 1.2 * cm
    xi, wi, hi = x + folga, w - 2 * folga, h - 2 * folga
    topo = y + h - folga
    lado = 1.0 * cm if h < 12 * cm else 1.4 * cm

    corpo = corpo_max
    while True:
        cabecalho, texto = _blocos(func, dados, escola, corpo)
        h_cab = lado + 3 + _medir(cabecalho, wi)
        h_ass = _altura_assinatura(corpo, chefe, escala_carimbo, bool(carimbo))
        total = h_cab + _medir(texto, wi) + h_ass
        if total <= hi or corpo <= CORPO_MINIMO:
            break
        corpo -= 0.25

    # Texto excepcionalmente longo: reduz tudo proporcionalmente, sem nunca cortar
    escala = min(1.0, hi / total)
    c.saveState()
    if escala < 1.0:
        c.translate(x + w / 2, topo)
        c.scale(escala, escala)
        c.translate(-(x + w / 2), -topo)
    sobra = max(0.0, hi - total)
    c.drawImage(logo, x + (w - lado) / 2, topo - lado, width=lado, height=lado, mask='auto', preserveAspectRatio=True)
    depois = _desenhar_blocos(c, cabecalho, xi, topo - lado - 3, wi)
    depois = _desenhar_blocos(c, texto, xi, depois - min(sobra * 0.2, 1.2 * cm), wi)
    _assinatura(c, xi, depois - min(sobra * 0.3, 2.5 * cm), wi, h_ass, corpo, chefe, carimbo, escala_carimbo)
    c.restoreState()


@documento('guia')
def gerar_guias_marcha_pdf(escola, funcionarios, dados, chefe, por_pagina=1, carimbo=None) -> bytes:
    """`funcionarios`: dicts com `nome`. `dados`: tipo, finalidade, destino, datas, transporte, observacoes, local,
    data_emissao (None = em branco), numero_inicial. `chefe`: {'nome', 'genero', 'categoria'}.
    `carimbo`: {'escola', 'nivel', 'doc'} ou None."""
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
    cel_w, cel_h = largura / colunas, altura / linhas
    inicial = dados.get('numero_inicial')
    emissao = dados.get('data_emissao')
    ano = (emissao or datetime.date.today()).year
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
        m = 0.8 * cm if por_pagina == 1 else 0.3 * cm
        ret = (col * cel_w + m, altura - (lin + 1) * cel_h + m, cel_w - 2 * m, cel_h - 2 * m)
        dados_guia = {**dados, 'numero': inicial + i if inicial else None, 'ano': ano}
        _desenhar_guia(c, ret, func, dados_guia, escola, chefe, logo, corpo_max, escala_carimbo, carimbo)
    c.showPage()
    c.save()
    return buffer.getvalue()
