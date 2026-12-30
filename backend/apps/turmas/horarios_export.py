"""PDF e Excel dos horários (regras: docs/REGRAS_EXCEL_E_PDF.md): Times New Roman 12 e gravação segura."""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.pagebreak import Break
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm

from apps.documentos.services.pdf_service import (
    PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, gerar_cabecalho_mec, getSampleStyleSheet,
)
from apps.documentos.services.xlsx_seguro import guardar_xlsx_seguro
from apps.tenants.identidade_visual import cor_titulo, documento

AZUL = colors.HexColor('#1E3A8A')
RASCUNHO_AVISO = 'RASCUNHO — ainda não aprovado pelo Director'


def _esc(t):
    return str(t or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _partes(aula, ambito):
    """Linhas de uma célula: disciplina e, conforme o quadro, o professor ou a turma."""
    outra = aula['turma'] if ambito == 'professor' else aula['professor']
    partes = [aula['disciplina'], outra]
    if ambito == 'professor' and aula['sala']:
        partes.append(f'Sala {aula["sala"]}')
    return [p for p in partes if p]


@documento('lista')
def pdf_horarios(escola, ano, ambito, blocos, rascunho=False):
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    centro = ParagraphStyle('HoC', fontName='Times-Roman', alignment=1)
    cab = ParagraphStyle('HoH', fontName='Times-Bold', alignment=1, textColor=colors.white)
    titulo_st = ParagraphStyle('HoT', fontName='Times-Bold', alignment=1)
    el = []
    for k, (titulo, sub, quadros) in enumerate(blocos or [('HORÁRIOS', 'Ainda não há turmas.', [])]):
        if k:
            el.append(PageBreak())
        el += gerar_cabecalho_mec(styles, escola.nome, escola.provincia, escola.distrito, compacto=True, escola=escola)
        el.append(Paragraph(f'<b>{_esc(titulo.upper())}</b>', titulo_st))
        el.append(Paragraph(_esc(' · '.join(x for x in (f'Ano lectivo {ano}', sub) if x)), centro))
        if rascunho:
            el.append(Paragraph(f'<font color="#C00000"><b>{RASCUNHO_AVISO}</b></font>', centro))
        el.append(Spacer(1, 0.25 * cm))
        if not any(q['aulas'] for q in quadros):
            el.append(Paragraph('Ainda não há horário aprovado.', centro))
            continue
        for q in quadros:
            if not q['aulas']:
                continue
            if len(quadros) > 1:
                el.append(Paragraph(f'<b>Turno da {q["turno_nome"]}</b>', titulo_st))
            dados = [[Paragraph('Tempo', cab)] + [Paragraph(d['nome'], cab) for d in q['dias']]]
            for t in q['tempos']:
                linha = [Paragraph(f'<b>{t["tempo"]}º</b><br/>{t["inicio"]}–{t["fim"]}', centro)]
                for d in q['dias']:
                    textos = []
                    for a in t['celulas'][d['n']]:
                        p = _partes(a, ambito)
                        textos.append('<br/>'.join([f'<b>{_esc(p[0])}</b>'] + [_esc(x) for x in p[1:]]))
                    linha.append(Paragraph('<br/>'.join(textos) or '—', centro))
                dados.append(linha)
            larg_tempo = 2.6 * cm
            largura = (landscape(A4)[0] - 2.4 * cm - larg_tempo) / len(q['dias'])
            tabela = Table(dados, colWidths=[larg_tempo] + [largura] * len(q['dias']), repeatRows=1)
            cmds = [('BACKGROUND', (0, 0), (-1, 0), cor_titulo(AZUL)), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('BOX', (0, 0), (-1, -1), 1.2, AZUL), ('LINEBELOW', (0, 0), (-1, 0), 1.6, colors.HexColor('#C9A227')),
                    ('INNERGRID', (0, 1), (-1, -1), 0.4, colors.HexColor('#94A3B8'))]
            cmds += [('BACKGROUND', (0, i), (-1, i), colors.HexColor('#F1F5F9')) for i in range(2, len(dados), 2)]
            tabela.setStyle(TableStyle(cmds))
            el += [tabela, Spacer(1, 0.3 * cm)]
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                      topMargin=0.8 * cm, bottomMargin=0.8 * cm).build(el)
    return buf.getvalue()


@documento('lista')
def xlsx_horarios(escola, ano, ambito, blocos, rascunho=False):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Horários'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    azul, branco = PatternFill('solid', fgColor='1E3A8A'), Font(name='Times New Roman', size=12, bold=True, color='FFFFFF')
    negrito = Font(name='Times New Roman', size=12, bold=True)
    centrado = Alignment(horizontal='center', vertical='center', wrap_text=True)

    def titulo(texto, cor=None):
        ws.append([texto])
        ws.cell(ws.max_row, 1).font = Font(name='Times New Roman', size=12, bold=True, color=cor) if cor else negrito

    titulo((escola.nome or '').upper())
    titulo(f'HORÁRIOS LECTIVOS — Ano lectivo {ano}')
    if rascunho:
        titulo(RASCUNHO_AVISO, 'C00000')
    if not blocos:
        ws.append(['Ainda não há turmas.'])
    for k, (nome, sub, quadros) in enumerate(blocos):
        ws.append([])
        if k:
            ws.row_breaks.append(Break(id=ws.max_row))
        titulo(nome)
        if sub:
            ws.append([sub])
        if not any(q['aulas'] for q in quadros):
            ws.append(['Ainda não há horário aprovado.'])
            continue
        for q in quadros:
            if not q['aulas']:
                continue
            ws.append(['Tempo', 'Horas'] + [d['nome'] for d in q['dias']])
            for c in ws[ws.max_row]:
                c.fill, c.font, c.alignment = azul, branco, centrado
            for t in q['tempos']:
                ws.append([f'{t["tempo"]}º', f'{t["inicio"]}–{t["fim"]}'] + [
                    '\n'.join(' — '.join(_partes(a, ambito)) for a in t['celulas'][d['n']]) or '—' for d in q['dias']])
                for c in ws[ws.max_row]:
                    c.alignment = centrado
    return guardar_xlsx_seguro(wb)


COLUNAS_CARGA = ['Professor', 'Disciplina', 'Classe', 'Turma', 'Tempos/semana', 'No horário']


def _linhas_carga(carga):
    """Linhas da tabela: (células, é_total). Um total por professor."""
    saida = []
    for p in carga:
        if not p['linhas']:
            saida.append(([p['professor'], 'Sem turmas atribuídas', '—', '—', 0, 0], True))
            continue
        for disciplina, classe, turma, previstos, colocados in p['linhas']:
            saida.append(([p['professor'], disciplina, classe, turma, previstos, colocados], False))
        saida.append(([p['professor'], 'TOTAL', '', '', sum(x[3] for x in p['linhas']), sum(x[4] for x in p['linhas'])], True))
    return saida


@documento('lista')
def pdf_carga(escola, ano, carga, rascunho=False):
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    texto = ParagraphStyle('CaT', fontName='Times-Roman')
    centro = ParagraphStyle('CaC', fontName='Times-Roman', alignment=1)
    forte = ParagraphStyle('CaF', fontName='Times-Bold')
    forte_c = ParagraphStyle('CaFC', fontName='Times-Bold', alignment=1)
    cab = ParagraphStyle('CaH', fontName='Times-Bold', alignment=1, textColor=colors.white)
    el = gerar_cabecalho_mec(styles, escola.nome, escola.provincia, escola.distrito, compacto=True, escola=escola)
    el.append(Paragraph('<b>CARGA HORÁRIA DOS PROFESSORES</b>', forte_c))
    el.append(Paragraph(f'Ano lectivo {ano}', centro))
    if rascunho:
        el.append(Paragraph(f'<font color="#C00000"><b>{RASCUNHO_AVISO}</b></font>', centro))
    el.append(Spacer(1, 0.25 * cm))
    linhas = _linhas_carga(carga)
    if not linhas:
        el.append(Paragraph('Ainda não há professores cadastrados.', centro))
    else:
        dados = [[Paragraph(c, cab) for c in COLUNAS_CARGA]]
        for celulas, total in linhas:
            dados.append([Paragraph(_esc(str(v)), (forte if total else texto) if i < 4 else (forte_c if total else centro))
                          for i, v in enumerate(celulas)])
        larguras = [6.6 * cm, 6.2 * cm, 3.4 * cm, 3.6 * cm, 3.2 * cm, 2.8 * cm]
        tabela = Table(dados, colWidths=larguras, repeatRows=1)
        cmds = [('BACKGROUND', (0, 0), (-1, 0), cor_titulo(AZUL)), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('BOX', (0, 0), (-1, -1), 1.2, AZUL), ('LINEBELOW', (0, 0), (-1, 0), 1.6, colors.HexColor('#C9A227')),
                ('INNERGRID', (0, 1), (-1, -1), 0.4, colors.HexColor('#94A3B8'))]
        cmds += [('BACKGROUND', (0, i), (-1, i), colors.HexColor('#E2E8F0')) for i, (_, total) in enumerate(linhas, 1) if total]
        tabela.setStyle(TableStyle(cmds))
        el.append(tabela)
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                      topMargin=0.8 * cm, bottomMargin=0.8 * cm).build(el)
    return buf.getvalue()


@documento('lista')
def xlsx_carga(escola, ano, carga, rascunho=False):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Carga horária'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    azul, branco = PatternFill('solid', fgColor='1E3A8A'), Font(name='Times New Roman', size=12, bold=True, color='FFFFFF')
    negrito = Font(name='Times New Roman', size=12, bold=True)
    centrado = Alignment(horizontal='center', vertical='center', wrap_text=True)
    titulos = [((escola.nome or '').upper(), negrito), (f'CARGA HORÁRIA DOS PROFESSORES — Ano lectivo {ano}', negrito)]
    if rascunho:
        titulos.append((RASCUNHO_AVISO, Font(name='Times New Roman', size=12, bold=True, color='C00000')))
    for texto, fonte in titulos:
        ws.append([texto])
        ws.cell(ws.max_row, 1).font = fonte
    ws.append([])
    linhas = _linhas_carga(carga)
    if not linhas:
        ws.append(['Ainda não há professores cadastrados.'])
    else:
        ws.append(COLUNAS_CARGA)
        for c in ws[ws.max_row]:
            c.fill, c.font, c.alignment = azul, branco, centrado
        for celulas, total in linhas:
            ws.append(celulas)
            for i, c in enumerate(ws[ws.max_row]):
                if total:
                    c.font = negrito
                if i >= 4:
                    c.alignment = centrado
    return guardar_xlsx_seguro(wb)
