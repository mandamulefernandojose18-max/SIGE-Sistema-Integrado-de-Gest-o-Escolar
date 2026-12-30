"""PDF e Excel do Plano de Alunos e Turmas (docs/REGRAS_EXCEL_E_PDF.md)."""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm

from apps.documentos.services.pdf_service import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, gerar_cabecalho_mec, getSampleStyleSheet,
)
from apps.documentos.services.xlsx_seguro import guardar_xlsx_seguro
from apps.tenants.identidade_visual import cor_titulo, documento

AZUL = colors.HexColor('#1E3A8A')
CABECALHO = ['Classe', 'Secção / Área', 'Actual', 'Masculino', 'Feminino', 'Previsto', 'Turmas', 'Alunos por turma',
             'Turmas actuais']


def _esc(t):
    return str('' if t is None else t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _linhas(dados):
    """Uma linha por classe (ou por área, no 2º ciclo, com o total da classe) e o total geral."""
    linhas = []
    for c in dados['classes']:
        for i, g in enumerate(c['areas']):
            linhas.append([c['classe'], g['area'] if c['com_areas'] else '—',
                           c['actual'] if i == 0 else '', g['m'], g['f'], g['total'], g['turmas'], g['por_turma'],
                           g['turmas_actuais']])
        if c['com_areas'] and len(c['areas']) > 1:
            linhas.append([c['classe'], 'Total da classe', c['actual'], c['m'], c['f'], c['total'], c['turmas'], '',
                           c['turmas_actuais']])
    t = dados['totais']
    linhas.append(['TOTAL', '', t['actual'], t['m'], t['f'], t['total'], t['turmas'], '', t['turmas_actuais']])
    return linhas


def _resumo(dados):
    r = dados['recursos']
    saida = [('Salas necessárias', f"{r['salas_necessarias']} ({r['turnos']} turno(s))"),
             ('Salas registadas', r['salas_registadas']),
             ('Professores previstos', r['docentes_previstos'] or '—'),
             ('Professores actuais', r['docentes_actuais']),
             ('Concluintes previstos', sum(dados['concluintes'].values()))]
    if dados['totais'].get('inscritos'):
        saida.append(('Inscrições online (incluídas nos novos)', dados['totais']['inscritos']))
    saida += [(f"Cenário {c['nome'].lower()}", f"{c['total']} alunos, {c['turmas']} turmas") for c in dados['cenarios']]
    return saida


@documento('lista')
def pdf_plano(escola, dados, estado):
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    centro = ParagraphStyle('PaC', fontName='Times-Roman', alignment=1)
    normal = ParagraphStyle('PaN', fontName='Times-Roman')
    cab = ParagraphStyle('PaH', fontName='Times-Bold', alignment=1, textColor=colors.white)
    titulo = ParagraphStyle('PaT', fontName='Times-Bold', alignment=1)
    el = gerar_cabecalho_mec(styles, escola.nome, escola.provincia, escola.distrito, compacto=True, escola=escola)
    el.append(Paragraph(f"<b>PLANO DE ALUNOS E TURMAS — {dados['ano_destino']}</b>", titulo))
    el.append(Paragraph(f"Previsão a partir do ano lectivo {dados['ano_base']} · {_esc(estado)}", centro))
    el.append(Spacer(1, 0.3 * cm))

    linhas = _linhas(dados)
    tabela_dados = [[Paragraph(x, cab) for x in CABECALHO]]
    for ln in linhas:
        forte = ln[0] == 'TOTAL' or ln[1] == 'Total da classe'
        tabela_dados.append([Paragraph(f'<b>{_esc(x)}</b>' if forte else _esc(x), centro) for x in
                             ('' if v is None else v for v in ln)])
    util = landscape(A4)[0] - 2.4 * cm
    pesos = [2.8, 4.2, 1.8, 2.4, 2.3, 2.3, 1.9, 2.4, 2.1]
    estilo = [('BACKGROUND', (0, 0), (-1, 0), cor_titulo(AZUL)), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
              ('BOX', (0, 0), (-1, -1), 1.2, AZUL), ('LINEBELOW', (0, 0), (-1, 0), 1.6, colors.HexColor('#C9A227')),
              ('INNERGRID', (0, 1), (-1, -1), 0.4, colors.HexColor('#94A3B8'))]
    estilo += [('BACKGROUND', (0, i), (-1, i), colors.HexColor('#F1F5F9')) for i in range(2, len(tabela_dados), 2)]
    tabela = Table(tabela_dados, colWidths=[util * p / sum(pesos) for p in pesos], repeatRows=1)
    tabela.setStyle(TableStyle(estilo))
    el += [tabela, Spacer(1, 0.4 * cm)]
    # Resumo em duas colunas, para não passar linhas soltas para outra página.
    itens = [Paragraph(f'<b>{_esc(rotulo)}:</b> {_esc(valor)}', normal) for rotulo, valor in _resumo(dados)]
    meio = (len(itens) + 1) // 2
    pares = [[itens[i], itens[meio + i] if meio + i < len(itens) else ''] for i in range(meio)]
    el.append(Table(pares, colWidths=[util / 2] * 2, style=[('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                      topMargin=0.8 * cm, bottomMargin=0.8 * cm).build(el)
    return buf.getvalue()


@documento('lista')
def xlsx_plano(escola, dados, estado):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Plano'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    azul, branco = PatternFill('solid', fgColor='1E3A8A'), Font(name='Times New Roman', size=12, bold=True, color='FFFFFF')
    negrito = Font(name='Times New Roman', size=12, bold=True)
    centrado = Alignment(horizontal='center', vertical='center', wrap_text=True)
    for texto in ((escola.nome or '').upper(), f"PLANO DE ALUNOS E TURMAS — {dados['ano_destino']}",
                  f"Previsão a partir do ano lectivo {dados['ano_base']} · {estado}"):
        ws.append([texto])
        ws.cell(ws.max_row, 1).font = negrito
    ws.append([])
    ws.append(CABECALHO)
    for c in ws[ws.max_row]:
        c.fill, c.font, c.alignment = azul, branco, centrado
    for ln in _linhas(dados):
        ws.append(ln)
        forte = ln[0] == 'TOTAL' or ln[1] == 'Total da classe'
        for c in ws[ws.max_row]:
            c.alignment = centrado
            if forte:
                c.font = negrito
    ws.append([])
    for rotulo, valor in _resumo(dados):
        ws.append([rotulo, valor])
        ws.cell(ws.max_row, 1).font = negrito
    return guardar_xlsx_seguro(wb)
