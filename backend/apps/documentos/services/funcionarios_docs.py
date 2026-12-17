"""PDF e Excel da Lista de Funcionários da Secretaria.

Um só modelo (`montar_tabela`) alimenta os dois formatos, para que PDF e Excel tragam os mesmos dados.
O código de acesso (que é a senha inicial) e a fotografia nunca saem nestes documentos.
Regras de qualidade: docs/REGRAS_EXCEL_E_PDF.md (Times New Roman, cabeçalhos centrados, palavras inteiras,
Excel gravado por salvar_xlsx_padronizado -> guardar_xlsx_seguro).
"""
import datetime
import io
import re
from apps.tenants.identidade_visual import cor_titulo, documento

# (chave, cabeçalho, alinhamento à esquerda?, no PDF?)
COLUNAS = [
    ('n', 'N.º', False, True),
    ('nome', 'Nome Completo', True, True),
    ('funcao', 'Função', True, True),
    ('genero', 'Género', False, True),
    ('nascimento', 'Data de Nascimento', False, True),
    ('naturalidade', 'Naturalidade', True, True),
    ('documento', 'Documento de Identificação', True, True),
    ('categoria', 'Categoria', True, True),
    ('formacao', 'Área de Formação', True, True),
    ('nuit', 'NUIT', False, True),
    ('telefone', 'Telefone', False, True),
    ('estado', 'Estado', False, True),
    ('pai', 'Nome do Pai', True, False),
    ('mae', 'Nome da Mãe', True, False),
    ('deficiencia', 'Deficiência', True, False),
    ('admissao', 'Data de Admissão', False, False),
    ('email', 'E-mail', True, False),
]


def _data(v):
    if not v:
        return ''
    try:
        return datetime.date.fromisoformat(str(v)[:10]).strftime('%d/%m/%Y')
    except ValueError:
        return str(v)


def montar_tabela(funcionarios, filtros_texto=''):
    """`funcionarios`: dicts como os de secretaria_views._dados. Devolve o modelo comum aos dois formatos."""
    linhas = []
    for i, f in enumerate(funcionarios, start=1):
        nat = ', '.join(p for p in (f.get('naturalidade'), f.get('naturalidade_provincia')) if p)
        doc = ' '.join(p for p in (f.get('tipo_documento'), f.get('numero_documento')) if p)
        linhas.append({
            'n': i, 'nome': f.get('nome') or '', 'funcao': f.get('funcao') or '', 'genero': f.get('genero') or '',
            'nascimento': _data(f.get('data_nascimento')), 'naturalidade': nat, 'documento': doc,
            'categoria': f.get('categoria') or '', 'formacao': f.get('area_formacao') or '', 'nuit': f.get('nuit') or '',
            'telefone': f.get('telefone') or '', 'estado': 'Activo' if f.get('ativo') else 'Inactivo',
            'pai': f.get('nome_pai') or '', 'mae': f.get('nome_mae') or '', 'deficiencia': f.get('deficiencia') or '',
            'admissao': _data(f.get('data_admissao')),
            'email': '' if re.search(r'@sige\.edu\.mz$', f.get('email') or '', re.I) else (f.get('email') or ''),
        })
    total = len(linhas)
    activos = sum(1 for ln in linhas if ln['estado'] == 'Activo')
    sub = f'{total} funcionário(s): {activos} activo(s) e {total - activos} inactivo(s)'
    if filtros_texto:
        sub += f' — Filtro: {filtros_texto}'
    vazio = '' if total else 'Sem funcionários da Secretaria registados para esta selecção.'
    return {'titulo': 'LISTA DE FUNCIONÁRIOS DA SECRETARIA', 'subtitulo': sub, 'linhas': linhas, 'vazio': vazio,
            'emitido': datetime.date.today().strftime('%d/%m/%Y')}


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
@documento('lista')
def gerar_funcionarios_pdf(escola, funcionarios, filtros_texto='') -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    from .pdf_service import (
        _ReportLabSimpleDocTemplate, obter_tamanho_pagina, getSampleStyleSheet, gerar_cabecalho_mec,
        _estilo_denso, _obter_campo_escola,
    )
    from xml.sax.saxutils import escape

    modelo = montar_tabela(funcionarios, filtros_texto)
    cols = [c for c in COLUNAS if c[3]]
    buffer = io.BytesIO()
    page_size = obter_tamanho_pagina('landscape', padrao='landscape')
    doc = _ReportLabSimpleDocTemplate(buffer, pagesize=page_size, rightMargin=1.0 * cm, leftMargin=1.0 * cm,
                                      topMargin=0.8 * cm, bottomMargin=0.8 * cm)
    styles = getSampleStyleSheet()
    nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    prov = _obter_campo_escola(escola, 'provincia', '')
    dist = _obter_campo_escola(escola, 'distrito', '')
    NAVY, OURO = colors.HexColor('#1e3a8a'), colors.HexColor('#c9a227')
    s_tit = _estilo_denso('FsTit', parent=styles['Normal'], alignment=1, fontSize=13, leading=16, fontName='Times-Bold')
    s_sub = _estilo_denso('FsSub', parent=styles['Normal'], alignment=1, fontSize=10, leading=12.5, fontName='Times-Roman')
    s_c = _estilo_denso('FsC', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=1)
    s_l = _estilo_denso('FsL', fontName='Times-Roman', fontSize=9.5, leading=11.5, alignment=0)
    s_h = _estilo_denso('FsH', fontName='Times-Bold', fontSize=9.5, leading=11.5, alignment=1, textColor=colors.white)
    largura = page_size[0] - 2.0 * cm

    elements = list(gerar_cabecalho_mec(styles, nome, prov, dist, compacto=True, escola=escola))
    elements.append(Paragraph(escape(modelo['titulo']), s_tit))
    elements.append(Paragraph(escape(modelo['subtitulo']), s_sub))
    elements.append(Spacer(1, 0.25 * cm))
    if modelo['vazio']:
        elements.append(Paragraph(escape(modelo['vazio']), s_l))
    else:
        rows = [[Paragraph(escape(c[1]), s_h) for c in cols]]
        for ln in modelo['linhas']:
            rows.append([Paragraph(escape(str(ln[c[0]])), s_l if c[2] else s_c) for c in cols])
        minimo, natural = [], []
        for c in cols:
            palavras = c[1].split()
            # mínimo = maior palavra (cabeçalho ou conteúdo): nunca se parte uma palavra/número a meio
            tokens = [(w, 'Times-Bold') for w in palavras] + [(w, 'Times-Roman') for ln in modelo['linhas'] for w in str(ln[c[0]]).split()]
            w_min = max(stringWidth(w, fonte, 9.5) for w, fonte in tokens) + 10
            w_max = max([stringWidth(str(ln[c[0]]), 'Times-Roman', 9.5) for ln in modelo['linhas']] + [0]) + 10
            # Texto longo quebra nos espaços: limita a largura natural para o espaço sobrar a quem precisa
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
    ass = Table([[Paragraph('O Director da Escola', s_c)]], colWidths=[largura / 3], hAlign='RIGHT')
    ass.setStyle(TableStyle([('LINEABOVE', (0, 0), (0, 0), 0.6, colors.black)]))
    elements += [Spacer(1, 0.9 * cm), ass]
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
@documento('lista')
def gerar_funcionarios_xlsx(escola, funcionarios, filtros_texto='') -> bytes:
    import openpyxl
    from openpyxl.utils import get_column_letter
    from .excel_service import (
        configurar_pagina_excel, inserir_logo_cabecalho_xlsx, salvar_xlsx_padronizado, _obter_campo_escola,
        FONT_TITLE, FONT_SUBTITLE, FONT_REGULAR, FONT_REGULAR_BOLD, FONT_HEADER, FILL_NAVY,
        ALIGN_CENTER, ALIGN_LEFT, THIN_BORDER,
    )
    modelo = montar_tabela(funcionarios, filtros_texto)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Funcionários'
    configurar_pagina_excel(ws, orientacao='landscape')
    inserir_logo_cabecalho_xlsx(ws, escola, cell='A1')
    nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária')
    ncols = len(COLUNAS)
    fim = get_column_letter(ncols)
    textos = [
        ('REPÚBLICA DE MOÇAMBIQUE — MINISTÉRIO DA EDUCAÇÃO E CULTURA', FONT_SUBTITLE),
        (nome.upper(), FONT_TITLE), (modelo['titulo'], FONT_TITLE), (modelo['subtitulo'], FONT_REGULAR),
    ]
    for i, (txt, fonte) in enumerate(textos, start=1):
        ws.merge_cells(f'A{i}:{fim}{i}')
        ws[f'A{i}'] = txt
        ws[f'A{i}'].font = fonte
        ws[f'A{i}'].alignment = ALIGN_CENTER
        ws.row_dimensions[i].height = 40 if i == 4 else 24
    row = 6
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
                cel.font = FONT_REGULAR
                cel.alignment = ALIGN_LEFT if c[2] else ALIGN_CENTER
                cel.border = THIN_BORDER
                largura[ci - 1] = max(largura[ci - 1], min(len(str(v)) + 3, 45))
            row += 1
        for ci, w in enumerate(largura, start=1):
            ws.column_dimensions[get_column_letter(ci)].width = w
        row += 1
        ws.cell(row=row, column=1, value=f"Emitido em {modelo['emitido']}").font = FONT_REGULAR
        ws.cell(row=row + 2, column=2, value='O Director da Escola').font = FONT_REGULAR_BOLD
    buffer = io.BytesIO()
    salvar_xlsx_padronizado(wb, buffer)
    buffer.seek(0)
    return buffer.getvalue()
