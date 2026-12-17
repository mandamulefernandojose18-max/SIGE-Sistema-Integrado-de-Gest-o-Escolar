"""PDF dos Termos de Exame: um candidato por folha A4 (formulário; docs/REGRAS_EXCEL_E_PDF.md, regras 6 e 7).

Times New Roman, cabeçalhos centrados, notas negativas a vermelho e média final por extenso. O que não está
registado na ficha do aluno sai em branco para preencher à mão; nada é inventado."""
import datetime
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepInFrame, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.documentos.services.pdf_service import (
    DocumentoSemLogoError, _estilo_denso, formatar_data_extenso_pt, resolver_logo_documento_escola,
)
from apps.documentos.services.regras_medias import definir_limiar_positiva, limite_positiva

from .termos_servico import extenso_valores
from apps.tenants.identidade_visual import cor_titulo, documento

AZUL = colors.HexColor('#1E3A8A')
OURO = colors.HexColor('#C9A227')
CINZA = colors.HexColor('#94A3B8')
ZEBRA = colors.HexColor('#F1F5F9')
VERMELHO = '#C00000'
BRANCO = '__________________'
MARGEM_X, MARGEM_Y = 1.6 * cm, 1.2 * cm
LARGURA = A4[0] - 2 * MARGEM_X
ALTURA = A4[1] - 2 * MARGEM_Y - 12          # folga interior da moldura do ReportLab


def _estilo(nome, tam=11.5, fonte='Times-Roman', alinhamento=0, entre=1.35, cor=colors.black):
    return _estilo_denso(nome, fontName=fonte, fontSize=tam, leading=tam * entre, alignment=alinhamento,
                         textColor=cor)


def _reg(valor):
    valor = str(valor or '').strip()
    return f'<b>{escape(valor)}</b>' if valor else BRANCO


def _nota(v):
    if v is None:
        return '—'
    texto = f'{v:.1f}'.rstrip('0').rstrip('.').replace('.', ',')
    return f'<font color="{VERMELHO}">{texto}</font>' if v < limite_positiva() else texto


def _identificacao(termo, escola, turma, ano):
    a = termo['aluno']
    feminino = str(a.genero or '').strip().upper().startswith('F')
    o = 'a' if feminino else 'o'
    nascimento = formatar_data_extenso_pt(a.data_nascimento) if a.data_nascimento else ''
    area = str(turma.area or '').strip()
    area = '' if area.lower() in ('', 'geral', 'ensino geral', 'tronco comum') else area
    partes = [
        f'Termo do exame da {_reg(turma.grau_ano)}' + (f', área de {_reg(area)}' if area else '') +
        f', do ano lectivo de <b>{escape(str(ano))}</b>, prestado na {_reg(escola.nome)} pel{o} candidat{o} '
        f'<b>{escape(termo["nome"])}</b>',
        f'código {_reg(a.matricula)}',
        f'filh{o} de {_reg(a.pai)} e de {_reg(a.mae)}',
        f'natural do distrito de {_reg(a.distrito)}, província de {_reg(a.provincia)}',
        f'nascid{o} a {_reg(nascimento)}',
        f'portador{"a" if feminino else ""} de {escape(a.tipo_documento or "documento de identificação")} '
        f'n.º {_reg(a.numero_documento)}',
        f'da turma {_reg(turma.nome)}',
    ]
    return ', '.join(partes) + '.'


def _tabela_notas(termo):
    cab = _estilo('TeCab', 10, 'Times-Bold', 1, 1.15, colors.white)
    esq = _estilo('TeEsq', 10.5, entre=1.15)
    cen = _estilo('TeCen', 10.5, alinhamento=1, entre=1.15)
    titulos = ['Disciplina', 'Frequência', 'Exame<br/>1ª época', 'Exame<br/>2ª época', 'Média<br/>final', 'Resultado']
    dados = [[Paragraph(t, cab) for t in titulos]]
    for d in termo['disciplinas']:
        if d['excluido']:
            exames = ['—', '—']
        elif d['tem_exame']:
            exames = [_nota(d['exame_1']), _nota(d['exame_2'])]
        else:
            exames = ['Sem exame', '']
        dados.append([Paragraph(escape(d['disciplina']), esq), Paragraph(_nota(d['frequencia']), cen),
                      Paragraph(exames[0], cen), Paragraph(exames[1], cen), Paragraph(_nota(d['media']), cen),
                      Paragraph(escape(d['resultado']), cen)])
    larguras = [LARGURA - 12.0 * cm, 2.3 * cm, 2.2 * cm, 2.2 * cm, 2.0 * cm, 3.3 * cm]
    t = Table(dados, colWidths=larguras, repeatRows=1)
    cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), cor_titulo(AZUL)), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOX', (0, 0), (-1, -1), 1.2, AZUL), ('LINEBELOW', (0, 0), (-1, 0), 1.6, OURO),
        ('INNERGRID', (0, 1), (-1, -1), 0.4, CINZA),
    ]
    cmds += [('BACKGROUND', (0, i), (-1, i), ZEBRA) for i in range(2, len(dados), 2)]
    cmds += [('SPAN', (2, i), (3, i)) for i, d in enumerate(termo['disciplinas'], 1)
             if not d['tem_exame'] and not d['excluido']]
    t.setStyle(TableStyle(cmds))
    return t


def _assinaturas(assinantes):
    rotulo = _estilo('TeAssR', 11, 'Times-Bold', 1, 1.2)
    nome = _estilo('TeAssN', 10.5, alinhamento=1, entre=1.2)
    linhas = [[Paragraph(escape(r), rotulo) for r, _ in assinantes],
              ['', '', ''],
              [Paragraph('______________________', nome) for _ in assinantes],
              [Paragraph(escape(n or ''), nome) for _, n in assinantes]]
    t = Table(linhas, colWidths=[LARGURA / 3] * 3, rowHeights=[None, 1.1 * cm, None, None])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    return t


def _folha(termo, numero, escola, turma, ano, assinantes, logo_bytes, data_emissao):
    cab_b = _estilo('TeInstB', 11, 'Times-Bold', 1, 1.25)
    cab = _estilo('TeInst', 10, alinhamento=1, entre=1.25)
    texto = _estilo('TeTxt', alinhamento=4, entre=1.5)
    el = [Image(io.BytesIO(logo_bytes), width=1.5 * cm, height=1.5 * cm, kind='proportional'),
          Spacer(1, 0.1 * cm),
          Paragraph('REPÚBLICA DE MOÇAMBIQUE', cab_b), Paragraph('MINISTÉRIO DA EDUCAÇÃO E CULTURA', cab_b)]
    if escola.provincia:
        el.append(Paragraph(f'DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {escape(escola.provincia.upper())}', cab))
    if escola.distrito:
        el.append(Paragraph(
            f'SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {escape(escola.distrito.upper())}', cab))
    el += [
        Paragraph(escape(escola.nome.upper()), cab_b), Spacer(1, 0.35 * cm),
        Paragraph(f'TERMO DE EXAME N.º {numero:03d}/{escape(str(ano))}', _estilo('TeTit', 15, 'Times-Bold', 1, 1.25, AZUL)),
        Paragraph(f'Livro de Termos de Exame — folha n.º {numero}', _estilo('TeFolha', 10.5, alinhamento=1)),
        Spacer(1, 0.3 * cm), Paragraph(_identificacao(termo, escola, turma, ano), texto), Spacer(1, 0.3 * cm),
        _tabela_notas(termo), Spacer(1, 0.35 * cm),
    ]
    if termo['pendente']:
        el.append(Paragraph(f'Média final: {BRANCO} ({BRANCO}{BRANCO} valores). Resultado final: {BRANCO}', texto))
    else:
        media = termo['media_final']
        resultado = escape(termo['resultado'])
        if resultado.startswith('Reprovad'):
            resultado = f'<font color="{VERMELHO}">{resultado}</font>'
        el.append(Paragraph(
            f'Média final: <b>{_nota(float(media))}</b> (<b>{extenso_valores(media)}</b>). '
            f'Resultado final: <b>{resultado}</b>.', texto))
    local = escape(escola.distrito or '')
    data = formatar_data_extenso_pt(data_emissao)
    el += [
        Spacer(1, 0.15 * cm),
        Paragraph('Para constar se lavrou o presente termo, que vai ser assinado.', texto), Spacer(1, 0.3 * cm),
        Paragraph(f'{local}, aos {data}' if local else f'Aos {data}', _estilo('TeData', alinhamento=1)),
        Spacer(1, 0.5 * cm), _assinaturas(assinantes),
    ]
    # Turmas com muitas disciplinas: reduz o conjunto para caber sempre numa só folha
    return KeepInFrame(LARGURA, ALTURA, el, mode='shrink', hAlign='CENTER')


@documento('termo_exame')
def gerar_termos_exame_pdf(escola, turma, ano, candidatos, numeros, assinantes, data_emissao=None) -> bytes:
    """`candidatos`: saída de termos_servico.candidatos_da_turma; `numeros`: {aluno_id: número do termo};
    `assinantes`: três pares (cargo, nome)."""
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            'Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. '
            'Aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos.')
    definir_limiar_positiva(escola, turma.grau_ano, ano)
    data_emissao = data_emissao or datetime.date.today()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGEM_X, rightMargin=MARGEM_X, topMargin=MARGEM_Y,
                            bottomMargin=MARGEM_Y, title=f'Termos de Exame {ano}')
    el = []
    for i, termo in enumerate(candidatos):
        if i:
            el.append(PageBreak())
        el.append(_folha(termo, numeros[str(termo['aluno'].id)], escola, turma, ano, assinantes, logo_bytes,
                         data_emissao))
    doc.build(el)
    return buf.getvalue()
