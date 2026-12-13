"""PDF e Excel dos mapas estatísticos (Director de Classe e Delegado de Disciplina).

Segue docs/REGRAS_EXCEL_E_PDF.md: Excel por `gerar_lista_tabela_xlsx` (→ guardar_xlsx_seguro), PDF em Times New Roman,
tabelas com `Paragraph`, cabeçalho azul centrado repetido, moldura e zebra, notas negativas a vermelho.
"""
import io

from django.utils import timezone
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate

from apps.documentos.services.excel_service import gerar_lista_tabela_xlsx
from apps.notas.exames_pdf import _tabela

NOME_TRIMESTRE = {1: '1.º Trimestre', 2: '2.º Trimestre', 3: '3.º Trimestre'}


def _pct(v):
    return f'{v:.1f}'.replace('.', ',') + '%'


def _nota(v):
    return '—' if v is None else f'{v:.1f}'.replace('.', ',')


def _vermelho(txt):
    return f'<font color="#DC2626"><b>{txt}</b></font>'


# ----------------------------------------------------------------------------------------------- tabelas
def tabela_classe(dados):
    cab = ['Turma', 'Director de Turma', 'Inscritos H', 'Inscritos M', 'Inscritos T', 'Avaliados T',
           'Aprovados T', '% Aprov.', 'Reprovados T', '% Reprov.']
    linhas = []
    for t in dados['turmas']:
        linhas.append([t['turmaNome'], t['directorTurma'], t['inscritos']['h'], t['inscritos']['m'], t['inscritos']['total'],
                       t['avaliados']['total'], t['aprovados']['total'], _pct(t['aprovados']['pct']),
                       t['reprovados']['total'], _pct(t['reprovados']['pct'])])
    if dados['turmas']:
        s = dados['total']
        linhas.append([f'TOTAL DA CLASSE ({s["turmas"]} turmas)', '', s['inscritos']['h'], s['inscritos']['m'],
                       s['inscritos']['total'], s['avaliados']['total'], s['aprovados']['total'],
                       _pct(s['aprovados']['pct']), s['reprovados']['total'], _pct(s['reprovados']['pct'])])
    return cab, linhas


def tabela_delegado(blocos, trimestre):
    cab = ['Professor', 'Classe', 'Turma', 'Avaliados H', 'Avaliados M', 'Avaliados T', 'Positivas', '% Pos.',
           'Negativas', '% Neg.', 'Média']
    linhas = []
    for b in blocos:
        for ln in b['linhas']:
            t = ln['trimestres'][str(trimestre)]
            neg_pct = _pct(t['negativas']['pct'])
            linhas.append([b['professor'], ln['classe'], ln['turma'], t['avaliados']['h'], t['avaliados']['m'],
                           t['avaliados']['total'], t['positivas']['total'], _pct(t['positivas']['pct']),
                           t['negativas']['total'], neg_pct, _nota(t['media'])])
    return cab, linhas


# ----------------------------------------------------------------------------------------------- ficheiros
def xlsx_tabela(escola, titulo, subtitulo, cab, linhas):
    return gerar_lista_tabela_xlsx(escola, titulo, subtitulo, cab, [[str(c) for c in ln] for ln in linhas], orientacao='landscape')


def pdf_tabela(escola, titulo, subtitulo, cab, linhas, larguras_cm):
    from apps.turmas.export_turma import _assinatura_dap_fim, _emitido_em, _titulo, _topo_cabecalho
    from apps.documentos.services.pdf_service import Paragraph
    from reportlab.lib.styles import ParagraphStyle

    soma = sum(larguras_cm)
    util = 26.7
    larguras = [w * util / soma * cm for w in larguras_cm]
    corpo = []
    if linhas:
        corpo.append(_tabela(cab, linhas, larguras, esq=0))
    else:
        corpo.append(Paragraph('Ainda não há notas lançadas para este mapa.', ParagraphStyle('PdV', fontName='Times-Roman')))
    corpo.append(Paragraph(_emitido_em(), ParagraphStyle('PdE', fontName='Times-Italic')))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.0 * cm, bottomMargin=1.2 * cm)
    doc.build([_topo_cabecalho(escola)] + _titulo(titulo, subtitulo) + corpo + _assinatura_dap_fim(escola))
    return buf.getvalue()


def nome_ficheiro(prefixo, *partes):
    import re
    base = '_'.join(str(p) for p in (prefixo,) + partes if p)
    return re.sub(r'[^A-Za-z0-9._-]+', '_', base).strip('_') or 'mapa'


def agora():
    return timezone.localtime()
