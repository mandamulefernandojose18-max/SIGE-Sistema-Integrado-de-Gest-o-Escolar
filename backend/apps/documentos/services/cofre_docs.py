"""PDF e Excel do Cofre de Credenciais do Super Admin (utilizadores de UMA escola, com o filtro de sector/portal).

Um só modelo (`montar_tabela`) alimenta os dois formatos, para que PDF e Excel tragam os mesmos dados.
DOCUMENTO CONFIDENCIAL: traz as senhas (inicial ou actual) que só o Super Admin pode ver; a rota que o gera
responde com `Cache-Control: no-store` e regista a exportação na auditoria.
Regras de qualidade: docs/REGRAS_EXCEL_E_PDF.md (Times New Roman, cabeçalhos centrados, palavras inteiras,
Excel gravado por salvar_xlsx_padronizado -> guardar_xlsx_seguro).
"""
import datetime
import io

from apps.tenants.identidade_visual import cor_titulo, documento

# (chave, cabeçalho, alinhamento à esquerda?)
COLUNAS = [
    ('n', 'N.º', False),
    ('nome', 'Nome Completo', True),
    ('perfil', 'Perfil / Sector', True),
    ('codigo', 'Código de Acesso', False),
    ('senha', 'Senha', False),
    ('situacao', 'Situação da Senha', True),
    ('telefone', 'Telefone', False),
    ('estado', 'Estado', False),
]

SITUACAO = {
    'inicial': 'Inicial (ainda não a mudou)',
    'actual': 'Escolhida pela pessoa',
    '': 'Sem cópia: repor em Gerir Senha',
}


def montar_tabela(usuarios, senhas, filtros_texto=''):
    """`usuarios`: instâncias de Usuario; `senhas`: ``{id: (senha, tipo)}`` de ``senhas_em_lote``."""
    linhas = []
    for i, u in enumerate(usuarios, start=1):
        senha, tipo = senhas.get(u.id, ('', ''))
        linhas.append({
            'n': i, 'nome': u.nome or '', 'perfil': u.funcao or u.get_role_display(), 'codigo': u.codigo_acesso or '',
            'senha': senha or '—', 'situacao': SITUACAO.get(tipo, SITUACAO['']), 'telefone': u.telefone or '',
            'estado': 'Activo' if (u.ativo and u.is_active) else 'Inactivo',
        })
    total = len(linhas)
    sub = f'{total} utilizador(es)'
    if filtros_texto:
        sub += f' — {filtros_texto}'
    vazio = '' if total else 'Sem utilizadores para esta selecção.'
    return {'titulo': 'REGISTO CONFIDENCIAL DE CONTAS E SENHAS', 'subtitulo': sub, 'linhas': linhas, 'vazio': vazio,
            'emitido': datetime.date.today().strftime('%d/%m/%Y'),
            'aviso': 'Documento confidencial: entregue cada senha só à pessoa e destrua este documento depois de usar.'}


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
@documento('lista')
def gerar_cofre_pdf(escola, usuarios, senhas, filtros_texto='') -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    from .pdf_service import (
        _ReportLabSimpleDocTemplate, obter_tamanho_pagina, getSampleStyleSheet, gerar_cabecalho_mec,
        _estilo_denso, _obter_campo_escola,
    )
    from xml.sax.saxutils import escape

    modelo = montar_tabela(usuarios, senhas, filtros_texto)
    cols = COLUNAS
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina('landscape', padrao='landscape')
    doc = _ReportLabSimpleDocTemplate(buffer, pagesize=page_size, rightMargin=1.0 * cm, leftMargin=1.0 * cm,
                                      topMargin=0.8 * cm, bottomMargin=0.8 * cm)
    styles = getSampleStyleSheet()
    nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    prov = _obter_campo_escola(escola, 'provincia', '')
    dist = _obter_campo_escola(escola, 'distrito', '')
    NAVY, OURO = colors.HexColor('#1e3a8a'), colors.HexColor('#c9a227')
    s_tit = _estilo_denso('CfTit', parent=styles['Normal'], alignment=1, fontSize=13, leading=16, fontName='Times-Bold')
    s_sub = _estilo_denso('CfSub', parent=styles['Normal'], alignment=1, fontSize=10, leading=12.5, fontName='Times-Roman')
    s_av = _estilo_denso('CfAv', parent=styles['Normal'], alignment=1, fontSize=9.5, leading=12, fontName='Times-Italic',
                         textColor=colors.HexColor('#b91c1c'))
    s_c = _estilo_denso('CfC', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1)
    s_l = _estilo_denso('CfL', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=0)
    s_h = _estilo_denso('CfH', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.white)
    largura = page_size[0] - 2.0 * cm

    elements = list(gerar_cabecalho_mec(styles, nome, prov, dist, compacto=True, escola=escola))
    elements.append(Paragraph(escape(modelo['titulo']), s_tit))
    elements.append(Paragraph(escape(modelo['subtitulo']), s_sub))
    elements.append(Paragraph(escape(modelo['aviso']), s_av))
    elements.append(Spacer(1, 0.25 * cm))
    if modelo['vazio']:
        elements.append(Paragraph(escape(modelo['vazio']), s_l))
    else:
        rows = [[Paragraph(escape(c[1]), s_h) for c in cols]]
        for ln in modelo['linhas']:
            rows.append([Paragraph(escape(str(ln[c[0]])), s_l if c[2] else s_c) for c in cols])
        minimo, natural = [], []
        for c in cols:
            # mínimo = maior palavra (cabeçalho ou conteúdo): nunca se parte uma palavra/número a meio
            tokens = [(w, 'Times-Bold') for w in c[1].split()] + [(w, 'Times-Roman') for ln in modelo['linhas'] for w in str(ln[c[0]]).split()]
            w_min = max(stringWidth(w, fonte, 9.5) for w, fonte in tokens) + 10
            w_max = max([stringWidth(str(ln[c[0]]), 'Times-Roman', 9.5) for ln in modelo['linhas']] + [0]) + 10
            minimo.append(w_min)
            natural.append(max(min(w_max, 150), w_min))
        tot = sum(natural)
        if tot > largura:
            livre, exc = largura - sum(minimo), tot - sum(minimo)
            larg = [m + (nt - m) * (livre / exc if exc > 0 else 0) for m, nt in zip(minimo, natural)]
        else:
            larg = [nt + (largura - tot) * (nt / tot) for nt in natural]
        larg[-1] += largura - sum(larg)
        t = Table(rows, colWidths=larg, repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), cor_titulo(NAVY)), ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#94a3b8')),
            ('BOX', (0, 0), (-1, -1), 1.4, NAVY), ('LINEBELOW', (0, 0), (-1, 0), 1.4, OURO),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3), ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f1f5f9')]),
        ]))
        elements.append(t)
    elements.append(Spacer(1, 0.3 * cm))
    elements.append(Paragraph(escape(f"Emitido em {modelo['emitido']}"), s_l))
    ass = Table([[Paragraph('O Super Administrador', s_c)]], colWidths=[largura / 3], hAlign='RIGHT')
    ass.setStyle(TableStyle([('LINEABOVE', (0, 0), (0, 0), 0.6, colors.black)]))
    elements += [Spacer(1, 0.9 * cm), ass]
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
@documento('lista')
def gerar_cofre_xlsx(escola, usuarios, senhas, filtros_texto='') -> bytes:
    import openpyxl
    from openpyxl.utils import get_column_letter
    from .excel_service import (
        configurar_pagina_excel, inserir_logo_cabecalho_xlsx, salvar_xlsx_padronizado, _obter_campo_escola,
        FONT_TITLE, FONT_SUBTITLE, FONT_REGULAR, FONT_REGULAR_BOLD, FONT_HEADER, FILL_NAVY,
        ALIGN_CENTER, ALIGN_LEFT, THIN_BORDER,
    )
    modelo = montar_tabela(usuarios, senhas, filtros_texto)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Cofre'
    configurar_pagina_excel(ws, orientacao='landscape')
    inserir_logo_cabecalho_xlsx(ws, escola, cell='A1')
    nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    ncols = len(COLUNAS)
    fim = get_column_letter(ncols)
    textos = [
        ('REPÚBLICA DE MOÇAMBIQUE — MINISTÉRIO DA EDUCAÇÃO E CULTURA', FONT_SUBTITLE),
        (nome.upper(), FONT_TITLE), (modelo['titulo'], FONT_TITLE), (modelo['subtitulo'], FONT_REGULAR),
        (modelo['aviso'], FONT_REGULAR),
    ]
    for i, (txt, fonte) in enumerate(textos, start=1):
        ws.merge_cells(f'A{i}:{fim}{i}')
        ws[f'A{i}'] = txt
        ws[f'A{i}'].font = fonte
        ws[f'A{i}'].alignment = ALIGN_CENTER
        ws.row_dimensions[i].height = 40 if i in (4, 5) else 24
    row = 7
    if modelo['vazio']:
        ws.merge_cells(f'A{row}:{fim}{row}')
        ws[f'A{row}'] = modelo['vazio']
        ws[f'A{row}'].font = FONT_REGULAR
        ws[f'A{row}'].alignment = ALIGN_LEFT
    else:
        largura = []
        for ci, c in enumerate(COLUNAS, start=1):
            cel = ws.cell(row=row, column=ci, value=c[1])
            cel.font, cel.fill, cel.alignment, cel.border = FONT_HEADER, FILL_NAVY, ALIGN_CENTER, THIN_BORDER
            largura.append(max(len(p) for p in c[1].split()) + 3)
        ws.row_dimensions[row].height = 36
        row += 1
        for ln in modelo['linhas']:
            for ci, c in enumerate(COLUNAS, start=1):
                v = ln[c[0]]
                cel = ws.cell(row=row, column=ci, value=v)
                cel.font = FONT_REGULAR_BOLD if c[0] == 'senha' else FONT_REGULAR
                cel.alignment = ALIGN_LEFT if c[2] else ALIGN_CENTER
                cel.border = THIN_BORDER
                largura[ci - 1] = max(largura[ci - 1], min(len(str(v)) + 3, 45))
            row += 1
        for ci, w in enumerate(largura, start=1):
            ws.column_dimensions[get_column_letter(ci)].width = w
        row += 1
        ws.cell(row=row, column=1, value=f"Emitido em {modelo['emitido']}").font = FONT_REGULAR
        ws.cell(row=row + 2, column=2, value='O Super Administrador').font = FONT_REGULAR_BOLD
    buffer = io.BytesIO()
    salvar_xlsx_padronizado(wb, buffer)
    buffer.seek(0)
    return buffer.getvalue()
