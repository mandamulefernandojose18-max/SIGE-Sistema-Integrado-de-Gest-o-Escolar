"""
Serviço de Exportação em Word (DOCX) — SIGEIMA (Sistema Informático de Gestão Escolar Integrada e Monitoria Académica)
Gera documentos oficiais rigorosamente formatados em Times New Roman, tamanho 12, espaçamento 1,5,
com margens ajustadas, sem corte de conteúdo e controle preciso de orientação
(Horizontal/Landscape para Pautas e Vertical/Portrait para Boletins, Declarações e Certificados).
"""
from .area_aluno import sufixo_area
from .assinantes import assinantes_da_escola
from .modelos_documento import _data
from .regras_medias import limite_positiva
import io
import datetime
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.section import WD_ORIENTATION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from apps.tenants.identidade_visual import documento

def aplicar_fonte_times(run, pt_size=12, bold=False, italic=False, color_rgb=None):
    """
    Aplica estritamente a fonte Times New Roman em run do Word.
    Regra Mandatória SIGEIMA: Todo/qualquer documento descarregado é sempre em Times New Roman, tamanho 12.
    """
    run.font.name = 'Times New Roman'
    run.font.size = Pt(12)  # Regra universal do sistema: tamanho 12 fixo
    run.bold = bold
    run.italic = italic
    if color_rgb:
        if isinstance(color_rgb, (tuple, list)):
            run.font.color.rgb = RGBColor(*color_rgb)
        else:
            run.font.color.rgb = color_rgb
    else:
        run.font.color.rgb = RGBColor(0x11, 0x11, 0x11)
    
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:ascii'), 'Times New Roman')
    rFonts.set(qn('w:hAnsi'), 'Times New Roman')
    rFonts.set(qn('w:cs'), 'Times New Roman')

def configurar_secao_pagina(doc, orientacao='portrait', margem_pol=0.6):
    """Configura tamanho A4, orientação e estilo global em Times New Roman 12 com espaçamento 1,5."""
    section = doc.sections[0]
    section.top_margin = Inches(margem_pol)
    section.bottom_margin = Inches(margem_pol)
    section.left_margin = Inches(margem_pol)
    section.right_margin = Inches(margem_pol)
    
    if orientacao.lower() in ('landscape', 'horizontal'):
        section.orientation = WD_ORIENTATION.LANDSCAPE
        section.page_width = Inches(11.69)   # 297 mm
        section.page_height = Inches(8.27)   # 210 mm
    else:
        section.orientation = WD_ORIENTATION.PORTRAIT
        section.page_width = Inches(8.27)    # 210 mm
        section.page_height = Inches(11.69)  # 297 mm

    # Configuração mandatória do estilo normal
    try:
        normal_style = doc.styles['Normal']
        normal_style.font.name = 'Times New Roman'
        normal_style.font.size = Pt(12)
        normal_style.paragraph_format.line_spacing = 1.5
        rPr = normal_style.element.get_or_add_rPr()
        rFonts = rPr.get_or_add_rFonts()
        rFonts.set(qn('w:ascii'), 'Times New Roman')
        rFonts.set(qn('w:hAnsi'), 'Times New Roman')
        rFonts.set(qn('w:cs'), 'Times New Roman')
    except Exception:
        pass

def finalizar_formatacao_documento_docx(doc):
    """
    Passagem final mandatória em todo documento DOCX antes do salvamento:
    Garante que 100% dos parágrafos (texto geral e no interior de tabelas)
    estejam rigorosamente em tamanho 12, espaçamento 1,5 e em Times New Roman.
    """
    for p in doc.paragraphs:
        p.paragraph_format.line_spacing = 1.5
        for r in p.runs:
            aplicar_fonte_times(r, pt_size=12, bold=r.bold, italic=r.italic, color_rgb=getattr(getattr(r, 'font', None), 'color', None) and r.font.color.rgb)

    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.line_spacing = 1.5
                    for r in p.runs:
                        aplicar_fonte_times(r, pt_size=12, bold=r.bold, italic=r.italic, color_rgb=getattr(getattr(r, 'font', None), 'color', None) and r.font.color.rgb)

def compactar_documento_docx(doc, tamanho_pt=10, espacamento=1.0):
    """Reduz tamanho e espaçamento de todo o conteúdo (usado em documentos que devem caber numa só página)."""
    paragrafos = list(doc.paragraphs)
    for tab in doc.tables:
        for row in tab.rows:
            for cell in row.cells:
                paragrafos.extend(cell.paragraphs)
    for p in paragrafos:
        p.paragraph_format.line_spacing = espacamento
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0) if p.text.strip() else Pt(2)
        for r in p.runs:
            r.font.size = Pt(tamanho_pt)


def salvar_docx_padronizado(doc, buffer):
    """Aplica a padronização universal obrigatória (Times New Roman 12, espaçamento 1,5) e grava o buffer."""
    finalizar_formatacao_documento_docx(doc)
    doc.save(buffer)

def aplicar_cant_split_tabela(table):
    """Impede que linhas da tabela sejam cortadas de forma indesejada entre páginas."""
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement('w:cantSplit'))
    if len(table.rows) > 0:
        header_trPr = table.rows[0]._tr.get_or_add_trPr()
        header_trPr.append(OxmlElement('w:tblHeader'))

def set_cell_border(cell, **kwargs):
    """Define bordas finas sólidas para células."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement('w:tcBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = 'w:{}'.format(edge)
            element = OxmlElement(tag)
            element.set(qn('w:val'), edge_data.get('val', 'single'))
            element.set(qn('w:sz'), str(edge_data.get('sz', 4)))
            element.set(qn('w:space'), '0')
            element.set(qn('w:color'), edge_data.get('color', '555555'))
            tcBorders.append(element)
    tcPr.append(tcBorders)

def set_cell_shading(cell, color_hex):
    """Aplica cor de fundo em célula docx."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), color_hex.lstrip('#'))
    tcPr.append(shd)

def _obter_campo_escola(escola, campo, padrao=''):
    if not escola:
        return padrao
    if isinstance(escola, dict):
        return escola.get(campo, padrao) or padrao
    return getattr(escola, campo, padrao) or padrao

def inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.85):
    """
    Insere o logótipo oficial que a instituição escolheu para documentos centralizado no Word.
    Regra Mandatória: Nenhum documento deve ser descarregado sem o logótipo que a instituição terá escolhido para documentos.
    """
    from .pdf_service import resolver_logo_documento_escola, DocumentoSemLogoError
    logo_bytes, _, _, _ = resolver_logo_documento_escola(escola)
    if not logo_bytes:
        raise DocumentoSemLogoError(
            "Nenhum documento pode ser descarregado sem o logótipo que a instituição escolheu para usar em documentos. "
            "Por favor, aceda às Configurações da Escola (Identidade Visual) para definir o logótipo oficial nos documentos."
        )
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run()
    run.add_picture(io.BytesIO(logo_bytes), width=Inches(largura_pol))
    return p

# ==================== 1. PAUTA GERAL DA TURMA (HORIZONTAL) ====================

@documento('pauta')
def gerar_pauta_docx(turma, escola, periodo, ano_letivo, dados_alunos, disciplinas, orientacao='landscape') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.45)

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.85)

    # Cabeçalho Oficial
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=12, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run("MINISTÉRIO DA EDUCAÇÃO E CULTURA")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    prov = (getattr(escola, 'provincia', 'Inhambane') or 'Inhambane').upper()
    dist = (getattr(escola, 'distrito', 'Massinga') or 'Massinga').upper()
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(2)
    r3 = p3.add_run(f"GOVERNO DA PROVÍNCIA DE {prov} — SDEJT DE {dist}")
    aplicar_fonte_times(r3, pt_size=10, bold=False)

    p_esc = doc.add_paragraph()
    p_esc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_esc.paragraph_format.space_after = Pt(6)
    esc_nome_pauta = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    r_esc = p_esc.add_run(esc_nome_pauta)
    aplicar_fonte_times(r_esc, pt_size=12, bold=True)

    # Título da Pauta
    periodo_str = periodo.replace('_', ' ').title() if periodo else 'Geral'
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(4)
    # 1.º Ciclo, classe de exame (7.ª–9.ª): Pauta de Frequência, com resultado por secção
    freq_1c = any('resultado_frequencia' in a for a in dados_alunos)
    titulo_pauta = "PAUTA DE FREQUÊNCIA" if freq_1c else "PAUTA OFICIAL DE APROVEITAMENTO"
    r_title = p_title.add_run(f"{titulo_pauta} — {periodo_str.upper()} / {ano_letivo}")
    aplicar_fonte_times(r_title, pt_size=12, bold=True)

    area_desc = f" | Área/Secção: {turma.area}" if getattr(turma, 'area', None) and str(turma.area).strip().lower() not in ('geral', 'ensino geral', 'tronco comum', '') else ""
    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(10)
    r_sub = p_sub.add_run(f"Turma: {turma.nome} | Grau/Classe: {turma.grau_ano}{area_desc} | Turno: {turma.turno}")
    aplicar_fonte_times(r_sub, pt_size=10.5, italic=True)

    # Tabela de Pauta
    headers = ['Nº', 'Nome Completo do Aluno'] + [(getattr(d, 'codigo', None) or getattr(d, 'nome', str(d))) for d in disciplinas] + ['Média', 'Resultado']
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    aplicar_cant_split_tabela(table)

    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = ""
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(str(h))
        aplicar_fonte_times(r, pt_size=9, bold=True)

    if not dados_alunos:
        row_cells = table.add_row().cells
        row_cells[0].text = '-'
        row_cells[1].text = 'Nenhum aluno registado nesta turma'
        for i in range(2, len(headers)):
            row_cells[i].text = '-'
    else:
        for idx, aluno in enumerate(dados_alunos, start=1):
            row_cells = table.add_row().cells
            row_cells[0].text = str(aluno.get('numero') or idx)
            row_cells[1].text = aluno.get('nome', '')
            
            for d_idx, d in enumerate(disciplinas, start=2):
                d_id = str(getattr(d, 'id', d))
                d_nome = str(getattr(d, 'nome', d))
                d_cod = str(getattr(d, 'codigo', d))
                notas_dict = aluno.get('notas', {}) if isinstance(aluno.get('notas'), dict) else {}
                disc_dict = aluno.get('disciplinas', {}) if isinstance(aluno.get('disciplinas'), dict) else {}
                n_info = notas_dict.get(d_id) or notas_dict.get(d_nome) or disc_dict.get(d_nome) or disc_dict.get(d_id) or disc_dict.get(d_cod) or {}
                if isinstance(n_info, dict):
                    val = n_info.get('media_final', n_info.get('nota', '-'))
                else:
                    val = n_info
                row_cells[d_idx].text = str(val if val is not None else '-')

            row_cells[-2].text = str(aluno.get('media_geral', '-'))
            res_val = str(aluno.get('resultado', 'Aprovado')).strip()
            if freq_1c:
                linhas_rf = (aluno.get('resultado_frequencia') or {}).get('linhas') or []
                res_val = '\n'.join(linhas_rf) if linhas_rf else 'Pendente'
            row_cells[-1].text = res_val

            for c_idx, cell in enumerate(row_cells):
                if cell.paragraphs:
                    p = cell.paragraphs[0]
                    if c_idx > 1:
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for r in p.runs:
                        aplicar_fonte_times(r, pt_size=8.5)

            if row_cells[-1].paragraphs and row_cells[-1].paragraphs[0].runs:
                r_res = row_cells[-1].paragraphs[0].runs[0]
                if res_val in ('Reprovado', 'R', 'Excluído') or (freq_1c and ('Exclu' in res_val or 'Reprov' in res_val)):
                    aplicar_fonte_times(r_res, pt_size=8.5, bold=True, color_rgb=RGBColor(220, 38, 38))
                else:
                    aplicar_fonte_times(r_res, pt_size=8.5, bold=True)

    doc.add_paragraph()
    p_foot = doc.add_paragraph()
    p_foot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_foot = p_foot.add_run(f"Documento processado informaticamente pelo SIGEIMA • {datetime.date.today().strftime('%d/%m/%Y')}")
    aplicar_fonte_times(r_foot, pt_size=9, italic=True, color_rgb=RGBColor(100, 100, 100))

    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 2. BOLETIM DE APROVEITAMENTO (VERTICAL) ====================

def inserir_conteudo_boletim_docx(doc, aluno, escola, ano_letivo, notas_disciplinas):
    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.9)

    # Cabeçalho da República
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=13, bold=True)

    prov = (getattr(escola, 'provincia', 'Inhambane') or 'Inhambane').upper()
    dist = (getattr(escola, 'distrito', 'Massinga') or 'Massinga').upper()
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run(f"GOVERNO DA PROVÍNCIA DE {prov}")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(2)
    r3 = p3.add_run(f"SERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {dist}")
    aplicar_fonte_times(r3, pt_size=10, bold=False)

    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    if not escola_nome.startswith('ESCOLA'):
        escola_nome = f"ESCOLA SECUNDÁRIA DE {escola_nome}"
    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p4.paragraph_format.space_after = Pt(2)
    r4 = p4.add_run(escola_nome)
    aplicar_fonte_times(r4, pt_size=12, bold=True)

    esc_id = _obter_campo_escola(escola, 'id', '1001')
    codigo_inst = _obter_campo_escola(escola, 'codigo_escola', None) or f"ESC-{str(esc_id)[:4].upper()}"
    p_cod = doc.add_paragraph()
    p_cod.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cod.paragraph_format.space_after = Pt(8)
    r_cod = p_cod.add_run(f"Código da Instituição: {codigo_inst}")
    aplicar_fonte_times(r_cod, pt_size=9, italic=True)

    # Linha divisória
    p_div = doc.add_paragraph()
    p_div.paragraph_format.space_after = Pt(8)
    r_div = p_div.add_run("―" * 58)
    r_div.font.color.rgb = RGBColor(50, 50, 50)

    # Título do Boletim
    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(12)
    r_tit = p_tit.add_run(f"BOLETIM DE APROVEITAMENTO ESCOLAR — ANO LECTIVO {ano_letivo or 2026}")
    aplicar_fonte_times(r_tit, pt_size=12, bold=True)

    # Dados do Aluno (Tabela de identificação)
    t_aluno = doc.add_table(rows=2, cols=2)
    t_aluno.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_aluno.style = 'Table Grid'
    aplicar_cant_split_tabela(t_aluno)

    turma_obj = getattr(aluno, 'turma', None)
    turma_nome = turma_obj.nome if turma_obj else '10ª Classe A'
    grau_nome = getattr(turma_obj, 'grau_ano', None) or getattr(aluno, 'classe', None) or '10ª Classe'
    classe_turma = f"{grau_nome} - {turma_nome}" if grau_nome not in turma_nome else turma_nome
    classe_turma += sufixo_area(aluno)  # Secção/Área de estudo consta no documento
    turno = getattr(turma_obj, 'turno', 'Manhã') if turma_obj else 'Manhã'

    aluno_nome_str = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper() if aluno else 'ALUNO'
    matricula_str = getattr(aluno, 'matricula', None) or getattr(aluno, 'codigo_matricula', '---')

    t_aluno.rows[0].cells[0].paragraphs[0].add_run("Nome do Aluno: ").bold = True
    r = t_aluno.rows[0].cells[0].paragraphs[0].add_run(aluno_nome_str)
    aplicar_fonte_times(r, pt_size=11, bold=True)

    t_aluno.rows[0].cells[1].paragraphs[0].add_run("Classe / Turma: ").bold = True
    r = t_aluno.rows[0].cells[1].paragraphs[0].add_run(classe_turma)
    aplicar_fonte_times(r, pt_size=11)

    t_aluno.rows[1].cells[0].paragraphs[0].add_run("Nº de Matrícula: ").bold = True
    r = t_aluno.rows[1].cells[0].paragraphs[0].add_run(matricula_str)
    aplicar_fonte_times(r, pt_size=11)

    t_aluno.rows[1].cells[1].paragraphs[0].add_run("Turno / Ano: ").bold = True
    r = t_aluno.rows[1].cells[1].paragraphs[0].add_run(f"{turno} | {ano_letivo or 2026}")
    aplicar_fonte_times(r, pt_size=11)

    for row in t_aluno.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    aplicar_fonte_times(run, pt_size=11)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Tabela de Disciplinas e Notas
    t_notas = doc.add_table(rows=1, cols=6)
    t_notas.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_notas.style = 'Table Grid'
    aplicar_cant_split_tabela(t_notas)

    cabecalhos = ['Disciplina Curricular', '1º Trim', '2º Trim', '3º Trim', 'Média Final', 'Situação']
    for idx, c in enumerate(cabecalhos):
        p = t_notas.rows[0].cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(c)
        aplicar_fonte_times(r, pt_size=10, bold=True)

    from .regras_medias import media_final_trimestral, media_global_completa
    medias_boletim = []

    for disc in notas_disciplinas:
        row = t_notas.add_row()
        nome_d = disc.get('nome') or disc.get('disciplina') or 'Disciplina'
        t1 = disc.get('t1', disc.get('trimestre1', '-'))
        t2 = disc.get('t2', disc.get('trimestre2', '-'))
        t3 = disc.get('t3', disc.get('trimestre3', '-'))
        # Boletim: a média final só aparece com as 3 notas trimestrais (1º, 2º e 3º).
        m_num = media_final_trimestral(t1, t2, t3)
        medias_boletim.append(m_num)
        if m_num is None:
            med, sit = '-', 'Pendente'
        else:
            med, sit = m_num, ('Aprovado' if m_num >= limite_positiva() else 'Reprovado')

        def _txt(v):
            return '-' if v in (None, '') else str(v)
        valores = [str(nome_d), _txt(t1), _txt(t2), _txt(t3), _txt(med), str(sit or '-')]
        for c_idx, val in enumerate(valores):
            p = row.cells[c_idx].paragraphs[0]
            if c_idx > 0:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(val)
            aplicar_fonte_times(r, pt_size=12, bold=(c_idx == 4))

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # Resumo do Conselho
    # Média global só quando todas as disciplinas têm média final (3 trimestres).
    media_global = media_global_completa(medias_boletim)
    if media_global is None:
        media_global = '-'
    resultado_geral = 'Transita' if (isinstance(media_global, (int, float)) and media_global >= limite_positiva()) else ('Não Transita' if isinstance(media_global, (int, float)) else 'Em Avaliação')

    p_res = doc.add_paragraph()
    p_res.paragraph_format.space_after = Pt(14)
    r_res1 = p_res.add_run("Decisão do Conselho de Avaliação: ")
    aplicar_fonte_times(r_res1, pt_size=12, bold=True)
    r_res2 = p_res.add_run(f"O aluno obteve o resultado de ")
    aplicar_fonte_times(r_res2, pt_size=12)
    r_res3 = p_res.add_run(f"{resultado_geral.upper()}")
    aplicar_fonte_times(r_res3, pt_size=12, bold=True)
    r_res4 = p_res.add_run(f" com Média Global de ")
    aplicar_fonte_times(r_res4, pt_size=12)
    r_res5 = p_res.add_run(f"{media_global} valores.")
    aplicar_fonte_times(r_res5, pt_size=12, bold=True)

    # Assinaturas
    doc.add_paragraph().paragraph_format.space_after = Pt(20)
    t_ass = doc.add_table(rows=1, cols=2)
    t_ass.alignment = WD_TABLE_ALIGNMENT.CENTER
    
    p_ass1 = t_ass.rows[0].cells[0].paragraphs[0]
    p_ass1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ass1.add_run("O Director de Turma\n\n__________________________________")
    for r in p_ass1.runs:
        aplicar_fonte_times(r, pt_size=11)

    p_ass2 = t_ass.rows[0].cells[1].paragraphs[0]
    p_ass2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ass2.add_run("O Director da Escola\n\n__________________________________")
    for r in p_ass2.runs:
        aplicar_fonte_times(r, pt_size=11)


@documento('boletim')
def gerar_boletim_docx(aluno, escola, ano_letivo, notas_disciplinas, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.6)
    inserir_conteudo_boletim_docx(doc, aluno, escola, ano_letivo, notas_disciplinas)
    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 3. DECLARAÇÃO COM NOTAS (VERTICAL) ====================

def inserir_conteudo_declaracao_docx(doc, aluno, escola, ano_letivo, notas_disciplinas, media_global=None, director_nome=None):
    prov = (getattr(escola, 'provincia', 'Inhambane') or 'Inhambane').upper()
    dist = (getattr(escola, 'distrito', 'Massinga') or 'Massinga').title()
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    dir_nome = director_nome or getattr(escola, 'director_nome', None) or ''

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.9)

    # Cabeçalho Oficial
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=13, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run(f"GOVERNO DA PROVÍNCIA DE {prov}")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(2)
    r3 = p3.add_run(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO E CULTURA DE {prov}")
    aplicar_fonte_times(r3, pt_size=10, bold=False)

    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p4.paragraph_format.space_after = Pt(12)
    r4 = p4.add_run(escola_nome)
    aplicar_fonte_times(r4, pt_size=12, bold=True)

    # Título
    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(56.7)  # Rigorosamente 2.0 cm do cabeçalho
    r_tit = p_tit.add_run("DECLARAÇÃO COM NOTAS")
    aplicar_fonte_times(r_tit, pt_size=14, bold=True)

    # Corpo da Declaração
    aluno_nome = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper()
    pai = getattr(aluno, 'pai', None) or '...........................................'
    mae = getattr(aluno, 'mae', None) or '...........................................'
    doc_tipo = getattr(aluno, 'tipo_documento', 'B.I.') or 'B.I.'
    doc_num = getattr(aluno, 'numero_documento', None) or getattr(aluno, 'bi_numero', None) or aluno.matricula or '---'
    grau_classe = (aluno.turma.grau_ano if aluno.turma and aluno.turma.grau_ano else getattr(aluno, 'classe', None)) or '10ª Classe'
    grau_classe += sufixo_area(aluno)  # Secção/Área de estudo consta no documento

    p_corp = doc.add_paragraph()
    p_corp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_corp.paragraph_format.space_after = Pt(12)
    p_corp.paragraph_format.line_spacing = 1.25

    texto_declaracao = (
        f"{dir_nome}, Director da {escola_nome}, declara que {aluno_nome}, "
        f"filho(a) de {pai} e de {mae}, portador(a) do {doc_tipo} nº {doc_num}, concluiu com aproveitamento "
        f"neste estabelecimento de ensino no ano lectivo de {ano_letivo or 2026} a {grau_classe}, "
        f"obtendo as seguintes classificações por disciplina:"
    )
    r_corp = p_corp.add_run(texto_declaracao)
    aplicar_fonte_times(r_corp, pt_size=12)

    # Tabela de Notas
    t_notas = doc.add_table(rows=1, cols=2)
    t_notas.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_notas.style = 'Table Grid'
    aplicar_cant_split_tabela(t_notas)

    p_h1 = t_notas.rows[0].cells[0].paragraphs[0]
    p_h1.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p_h1.add_run("Disciplina Curricular")
    aplicar_fonte_times(r, pt_size=12, bold=True)

    p_h2 = t_notas.rows[0].cells[1].paragraphs[0]
    p_h2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p_h2.add_run("Classificação Final (Valores)")
    aplicar_fonte_times(r, pt_size=12, bold=True)

    for disc in notas_disciplinas:
        row = t_notas.add_row()
        nome_d = disc.get('nome') or disc.get('disciplina') or 'Disciplina'
        nota = disc.get('media_anual', disc.get('mediaFinal', disc.get('media_final', disc.get('nota', '-'))))
        
        p_d = row.cells[0].paragraphs[0]
        r_d = p_d.add_run(str(nome_d))
        aplicar_fonte_times(r_d, pt_size=12)

        p_n = row.cells[1].paragraphs[0]
        p_n.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_n = p_n.add_run(str(nota if nota is not None else '-'))
        aplicar_fonte_times(r_n, pt_size=12, bold=True)

    # Média global da Classe: só quando TODAS as disciplinas têm média final.
    from .regras_medias import media_global_completa, media_final_disciplina, nota_numerica
    med_num = nota_numerica(media_global)
    if notas_disciplinas and media_global_completa(media_final_disciplina(d) for d in notas_disciplinas) is None:
        med_num = None
    p_med = doc.add_paragraph()
    p_med.paragraph_format.space_before = Pt(6)
    r_med = p_med.add_run(
        f"Média global da Classe: ( {int(round(med_num + 1e-9))} ) valores." if med_num is not None
        else "Média global da Classe: ( --- )"
    )
    aplicar_fonte_times(r_med, pt_size=12, bold=True)

    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    # Fecho
    p_fim = doc.add_paragraph()
    p_fim.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_fim.paragraph_format.space_after = Pt(20)
    hoje = datetime.date.today().strftime('%d de %B de %Y')
    r_fim = p_fim.add_run(
        f"E por ser verdade e me ter sido solicitada, mandei passar a presente declaração que vai por mim assinada "
        f"e autenticada com o carimbo a óleo em uso nesta instituição. {dist}, aos {hoje}."
    )
    aplicar_fonte_times(r_fim, pt_size=12)

    # Assinatura
    p_ass = doc.add_paragraph()
    p_ass.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ass = p_ass.add_run(f"O Director da Escola\n\n\n__________________________________\n{dir_nome}")
    aplicar_fonte_times(r_ass, pt_size=11, bold=True)


@documento('declaracao')
def gerar_declaracao_docx(aluno, escola, ano_letivo, notas_disciplinas, media_global=None, director_nome=None, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.55)
    doc.sections[0].bottom_margin = Inches(0.3937)  # 1.0 cm da margem inferior
    inserir_conteudo_declaracao_docx(doc, aluno, escola, ano_letivo, notas_disciplinas, media_global=media_global, director_nome=director_nome)
    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 4. CERTIFICADO DE HABILITAÇÕES (VERTICAL) ====================

def inserir_conteudo_certificado_docx(doc, aluno, escola, ano_letivo, notas_disciplinas, media_global=None, codigo_autenticidade=None):
    prov = (getattr(escola, 'provincia', 'Inhambane') or 'Inhambane').upper()
    dist = (getattr(escola, 'distrito', 'Massinga') or 'Massinga').title()
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()
    dir_nome = getattr(escola, 'director_nome', None) or ''

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.9)

    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=13, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run(f"GOVERNO DA PROVÍNCIA DE {prov}")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(14)
    r3 = p3.add_run(escola_nome)
    aplicar_fonte_times(r3, pt_size=12, bold=True)

    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(56.7)  # Rigorosamente 2.0 cm do cabeçalho
    r_tit = p_tit.add_run("CERTIFICADO DE HABILITAÇÕES LITERÁRIAS")
    aplicar_fonte_times(r_tit, pt_size=14, bold=True)

    aluno_nome = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper()
    grau_classe = (aluno.turma.grau_ano if aluno.turma and aluno.turma.grau_ano else getattr(aluno, 'classe', None)) or '12ª Classe'
    area = (aluno.turma.area if aluno.turma and aluno.turma.area else getattr(aluno, 'area', 'Ciências e Letras')) or 'Ciências e Letras'
    nasc = str(aluno.data_nascimento) if getattr(aluno, 'data_nascimento', None) else '---'

    p_corp = doc.add_paragraph()
    p_corp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_corp.paragraph_format.space_after = Pt(12)
    p_corp.paragraph_format.line_spacing = 1.25

    corpo = (
        f"Certifica-se que {aluno_nome}, nascido(a) a {nasc}, natural de {getattr(aluno, 'distrito', '') or '______'}, "
        f"província de {getattr(aluno, 'provincia', '') or '______'}, "
        f"concluiu com aproveitamento neste estabelecimento de ensino no ano lectivo de {ano_letivo or 2026} "
        f"a {grau_classe} (Área de {area}), com as seguintes classificações:"
    )
    r_corp = p_corp.add_run(corpo)
    aplicar_fonte_times(r_corp, pt_size=12)

    # Tabela com as notas
    t_notas = doc.add_table(rows=1, cols=2)
    t_notas.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_notas.style = 'Table Grid'
    aplicar_cant_split_tabela(t_notas)

    t_notas.rows[0].cells[0].paragraphs[0].add_run("Disciplina Curricular").bold = True
    t_notas.rows[0].cells[1].paragraphs[0].add_run("Nota Final (Valores)").bold = True

    for disc in notas_disciplinas:
        row = t_notas.add_row()
        nome_d = disc.get('nome') or disc.get('disciplina') or 'Disciplina'
        if disc.get('ano_distinto'):
            nome_d = f"{nome_d} ({disc['ano_distinto']})"
        nota = disc.get('media_anual', disc.get('mediaFinal', disc.get('media_final', disc.get('nota', '-'))))
        
        row.cells[0].paragraphs[0].add_run(str(nome_d))
        p = row.cells[1].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run(str(nota if nota is not None else '-')).bold = True

    for row in t_notas.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for r in p.runs:
                    aplicar_fonte_times(r, pt_size=12)

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    p_cod = doc.add_paragraph()
    p_cod.paragraph_format.space_after = Pt(16)
    from apps.certificados.services import codigo_certificado_conclusao
    cod_str = codigo_autenticidade or codigo_certificado_conclusao(aluno.escola, aluno)
    r_cod = p_cod.add_run(f"Código de Autenticação Digital: {cod_str}")
    aplicar_fonte_times(r_cod, pt_size=10, italic=True)

    # Assinatura
    p_ass = doc.add_paragraph()
    p_ass.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ass = p_ass.add_run(f"O Director da Escola\n\n\n__________________________________\n{dir_nome}")
    aplicar_fonte_times(r_ass, pt_size=11, bold=True)


@documento('certificado')
def gerar_certificado_docx(aluno, escola, ano_letivo, notas_disciplinas, media_global=None, codigo_autenticidade=None, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.55)
    doc.sections[0].bottom_margin = Inches(0.3937)  # 1.0 cm da margem inferior
    inserir_conteudo_certificado_docx(doc, aluno, escola, ano_letivo, notas_disciplinas, media_global=media_global, codigo_autenticidade=codigo_autenticidade)
    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 5. ACTA DE CONSELHO (HORIZONTAL) ====================

@documento('acta')
def gerar_acta_docx(turma, escola, periodo, ano_letivo, dados_alunos,
                    tabela_efectivo=None, tabela_aproveitamento=None,
                    disciplinas=None, trimestres_com_notas=None,
                    estatisticas=None, presidente=None, data_sessao=None,
                    orientacao='landscape', params_sessao=None, **kwargs) -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.4)

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.85)

    # Cabeçalho Oficial
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=12, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run("MINISTÉRIO DA EDUCAÇÃO E CULTURA")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    prov_str = (getattr(escola, 'provincia', '') or 'Inhambane').upper()
    dist_str = (getattr(escola, 'distrito', '') or 'Massinga').upper()

    p_dpe = doc.add_paragraph()
    p_dpe.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_dpe.paragraph_format.space_after = Pt(2)
    r_dpe = p_dpe.add_run(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {prov_str}\nSERVIÇO DISTRITAL DE EDUCAÇÃO, JUVENTUDE E TECNOLOGIA DE {dist_str}")
    aplicar_fonte_times(r_dpe, pt_size=9.5, bold=False)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(3)
    r3 = p3.add_run(f"{_obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()}")
    aplicar_fonte_times(r3, pt_size=11, bold=True)

    # Título da Acta e Subtítulo
    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(1)
    r_tit = p_tit.add_run(f"ACTA DO CONSELHO DE AVALIAÇÃO DA TURMA {turma.nome} — {ano_letivo or 2026}")
    aplicar_fonte_times(r_tit, pt_size=11, bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(4)
    r_sub = p_sub.add_run(f"SECTOR PEDAGÓGICO — {turma.grau_ano} | CURSO {'NOCTURNO' if (turma.turno or '').upper() == 'NOITE' else 'DIURNO'}")
    aplicar_fonte_times(r_sub, pt_size=9.5, bold=True, color_rgb=RGBColor(0x1e, 0x3a, 0x8a))

    # Sessão e Texto Protocolar
    ps = dict(params_sessao or {})
    p1_s = ps.get('presidenteT1') or presidente or '____________________'
    p2_s = ps.get('presidenteT2') or presidente or '____________________'
    p3_s = ps.get('presidenteT3') or presidente or '____________________'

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
        f"Sob presidência do senhor professor {p1_s} (Iº Trimestre); {p2_s} (IIº Trimestre); {p3_s} (IIIº Trimestre); "
        f"director/substituto do director de turma {dt_turma} da turma {turma.nome} do grupo da {turma.grau_ano}, "
        f"curso {curso_txt}, realizou-se o Conselho de Avaliação do Iº; IIº, IIIº, Trimestre no dia {dt1}; {dt2}; {dt3}, "
        f"com início às {hIni1} horas e {mIni1} minutos e com término às {hFim1} horas e {mFim1} minutos (Iº Trim); "
        f"{hIni2} horas e {mIni2} minutos e com término às {hFim2} horas e {mFim2} minutos (IIº Trim); "
        f"{hIni3} horas e {mIni3} minutos e com término às {hFim3} horas e {mFim3} minutos (IIIº Trim). "
        f"No final deste conselho colheram-se os resultados que abaixo vão discriminados de todos os membros que participaram:"
    )
    p_proto = doc.add_paragraph()
    p_proto.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_proto.paragraph_format.space_after = Pt(4)
    r_proto = p_proto.add_run(texto_protocolar)
    aplicar_fonte_times(r_proto, pt_size=8.5)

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

    # TABELA 1: Efectivos e Movimento (Fluxo contínuo imediatamente após a informação)
    p_t1_tit = doc.add_paragraph()
    p_t1_tit.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t1_tit.paragraph_format.space_before = Pt(2)
    p_t1_tit.paragraph_format.space_after = Pt(2)
    p_t1_tit.paragraph_format.keep_with_next = True
    r_t1_tit = p_t1_tit.add_run("1. APROVEITAMENTO POR TRIMESTRES E FIM DO ANO (EFECTIVOS E MOVIMENTO)")
    aplicar_fonte_times(r_t1_tit, pt_size=9.5, bold=True, color_rgb=RGBColor(0x1e, 0x3a, 0x8a))

    t1_doc = doc.add_table(rows=2, cols=10)
    t1_doc.alignment = WD_TABLE_ALIGNMENT.CENTER
    t1_doc.style = 'Table Grid'
    aplicar_cant_split_tabela(t1_doc)

    hdr1 = ['CATEGORIA', 'GÉN', 'Iº TRIMESTRE', '', 'IIº TRIMESTRE', '', 'IIIº TRIMESTRE', '', 'FIM DO ANO', '']
    hdr2 = ['', '', 'Nº', '%', 'Nº', '%', 'Nº', '%', 'Nº', '%']
    for idx, c in enumerate(hdr1):
        if c:
            p = t1_doc.rows[0].cells[idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(c)
            aplicar_fonte_times(r, pt_size=8, bold=True)
            set_cell_shading(t1_doc.rows[0].cells[idx], '1E3A8A')
            r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)
    for idx, c in enumerate(hdr2):
        if c:
            p = t1_doc.rows[1].cells[idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(c)
            aplicar_fonte_times(r, pt_size=7.5, bold=True)
            set_cell_shading(t1_doc.rows[1].cells[idx], '1E3A8A')
            r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

    # Mesclar cabeçalhos
    t1_doc.rows[0].cells[0].merge(t1_doc.rows[1].cells[0])
    t1_doc.rows[0].cells[1].merge(t1_doc.rows[1].cells[1])
    t1_doc.rows[0].cells[2].merge(t1_doc.rows[0].cells[3])
    t1_doc.rows[0].cells[4].merge(t1_doc.rows[0].cells[5])
    t1_doc.rows[0].cells[6].merge(t1_doc.rows[0].cells[7])
    t1_doc.rows[0].cells[8].merge(t1_doc.rows[0].cells[9])

    cats_te = [
        ('Matrículas / Efectivo Inicial', 'inscritos'),
        ('Desistentes', 'desistentes'),
        ('Transferidos', 'transferidos'),
        ('Falecidos', 'falecidos'),
        ('Perdeu Ano por Faltas', 'perdeuFaltas'),
        ('Anulou Matrícula', 'anulouMatricula'),
        ('Alunos Avaliados', 'avaliados'),
    ]

    for label, chave in cats_te:
        is_inicial = (chave == 'inscritos')
        for gen in ['H', 'M', 'HM']:
            row = t1_doc.add_row()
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

            vals = [label if gen == 'H' else '', gen, v_t1, p_t1, v_t2, p_t2, v_t3, p_t3, v_fa, p_fa]
            for c_i, v in enumerate(vals):
                p = row.cells[c_i].paragraphs[0]
                if c_i == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = p.add_run(v)
                aplicar_fonte_times(r, pt_size=7.5, bold=(gen == 'HM'))
            if gen == 'HM':
                for cell in row.cells[1:]:
                    set_cell_shading(cell, 'F1F5F9')

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # TABELA 2: Aproveitamento Pedagógico
    p_t2_tit = doc.add_paragraph()
    p_t2_tit.paragraph_format.space_after = Pt(4)
    r_t2_tit = p_t2_tit.add_run("2. APROVEITAMENTO PEDAGÓGICO POR FAIXAS E CRESCIMENTO")
    aplicar_fonte_times(r_t2_tit, pt_size=10, bold=True, color_rgb=RGBColor(0x1e, 0x3a, 0x8a))

    t2_doc = doc.add_table(rows=2, cols=13)
    t2_doc.alignment = WD_TABLE_ALIGNMENT.CENTER
    t2_doc.style = 'Table Grid'
    aplicar_cant_split_tabela(t2_doc)

    hdr2_1 = ['CLASSIFICAÇÃO', 'GÉN', 'Iº TRIMESTRE', '', 'IIº TRIMESTRE', '', 'IIIº TRIMESTRE', '', 'FIM DO ANO', '', 'CRESCIMENTO', '', '']
    hdr2_2 = ['', '', 'Nº', '%', 'Nº', '%', 'Nº', '%', 'Nº', '%', 'I-II', 'II-III', 'GLO']
    for idx, c in enumerate(hdr2_1):
        if c:
            p = t2_doc.rows[0].cells[idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(c)
            aplicar_fonte_times(r, pt_size=8, bold=True)
            set_cell_shading(t2_doc.rows[0].cells[idx], '1E3A8A')
            r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)
    for idx, c in enumerate(hdr2_2):
        if c:
            p = t2_doc.rows[1].cells[idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(c)
            aplicar_fonte_times(r, pt_size=7.5, bold=True)
            set_cell_shading(t2_doc.rows[1].cells[idx], '1E3A8A')
            r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

    t2_doc.rows[0].cells[0].merge(t2_doc.rows[1].cells[0])
    t2_doc.rows[0].cells[1].merge(t2_doc.rows[1].cells[1])
    t2_doc.rows[0].cells[2].merge(t2_doc.rows[0].cells[3])
    t2_doc.rows[0].cells[4].merge(t2_doc.rows[0].cells[5])
    t2_doc.rows[0].cells[6].merge(t2_doc.rows[0].cells[7])
    t2_doc.rows[0].cells[8].merge(t2_doc.rows[0].cells[9])
    t2_doc.rows[0].cells[10].merge(t2_doc.rows[0].cells[12])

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

    for label, chave, is_aprov in cats_ta:
        for gen in ['H', 'M', 'HM']:
            row = t2_doc.add_row()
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

            vals = [label if gen == 'H' else '', gen, v_t1, p_t1, v_t2, p_t2, v_t3, p_t3, v_fa, p_fa, c1_2, c2_3, c_glo]
            for c_i, v in enumerate(vals):
                p = row.cells[c_i].paragraphs[0]
                if c_i == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = p.add_run(v)
                aplicar_fonte_times(r, pt_size=7.5, bold=(gen == 'HM' or is_aprov))
            if is_aprov:
                for cell in row.cells:
                    set_cell_shading(cell, 'DCFCE7')
            elif gen == 'HM':
                for cell in row.cells[1:]:
                    set_cell_shading(cell, 'F1F5F9')

    # Fluxo contínuo para Tabela 3 e Lista de Alunos (sem quebra de página manual)
    p_sep = doc.add_paragraph()
    p_sep.paragraph_format.space_before = Pt(6)
    p_sep.paragraph_format.space_after = Pt(4)

    # TABELA 3: Aproveitamento por Disciplina
    if discs:
        p_t3_tit = doc.add_paragraph()
        p_t3_tit.paragraph_format.space_after = Pt(4)
        r_t3_tit = p_t3_tit.add_run("3. ÁREA CURRICULAR & ESTATÍSTICA PEDAGÓGICA POR DISCIPLINA")
        aplicar_fonte_times(r_t3_tit, pt_size=10, bold=True, color_rgb=RGBColor(0x1e, 0x3a, 0x8a))

        num_d = len(discs)
        t3_doc = doc.add_table(rows=2, cols=1 + num_d * 3)
        t3_doc.alignment = WD_TABLE_ALIGNMENT.CENTER
        t3_doc.style = 'Table Grid'
        aplicar_cant_split_tabela(t3_doc)

        p = t3_doc.rows[0].cells[0].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run("CLASSIFICAÇÃO")
        aplicar_fonte_times(r, pt_size=8, bold=True)
        set_cell_shading(t3_doc.rows[0].cells[0], '1E3A8A')
        r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

        for i, d in enumerate(discs):
            c_idx = 1 + i * 3
            p_d = t3_doc.rows[0].cells[c_idx].paragraphs[0]
            p_d.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_d = p_d.add_run(d.get('nome', '').upper())
            aplicar_fonte_times(r_d, pt_size=7.5, bold=True)
            set_cell_shading(t3_doc.rows[0].cells[c_idx], '1E3A8A')
            r_d.font.color.rgb = RGBColor(0xff, 0xff, 0xff)
            t3_doc.rows[0].cells[c_idx].merge(t3_doc.rows[0].cells[c_idx + 2])

            for sub_i, gen in enumerate(['H', 'M', 'HM']):
                p_g = t3_doc.rows[1].cells[c_idx + sub_i].paragraphs[0]
                p_g.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r_g = p_g.add_run(gen)
                aplicar_fonte_times(r_g, pt_size=7, bold=True)
                set_cell_shading(t3_doc.rows[1].cells[c_idx + sub_i], '1E3A8A')
                r_g.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

        t3_doc.rows[0].cells[0].merge(t3_doc.rows[1].cells[0])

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

        for f_label, f_key, f_type in faixas_disc:
            row = t3_doc.add_row()
            p_l = row.cells[0].paragraphs[0]
            r_l = p_l.add_run(f_label)
            aplicar_fonte_times(r_l, pt_size=7.5, bold=(f_type in ('neutral', 'success')))

            for i, d in enumerate(discs):
                c_idx = 1 + i * 3
                if f_type == 'docente':
                    p_sig = row.cells[c_idx].paragraphs[0]
                    p_sig.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r_sig = p_sig.add_run("_________________")
                    aplicar_fonte_times(r_sig, pt_size=6.5)
                    row.cells[c_idx].merge(row.cells[c_idx + 2])
                elif f_key == 'positivas_pct':
                    vals = [
                        f"{d.get('positivas', {}).get('pctH', 0)}%",
                        f"{d.get('positivas', {}).get('pctM', 0)}%",
                        f"{d.get('positivas', {}).get('pct', 0)}%"
                    ]
                    for sub_i, val in enumerate(vals):
                        p_v = row.cells[c_idx + sub_i].paragraphs[0]
                        p_v.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        r_v = p_v.add_run(val)
                        aplicar_fonte_times(r_v, pt_size=7, bold=True)
                else:
                    bloco = d.get(f_key, {})
                    vals = [str(bloco.get('h', 0)), str(bloco.get('m', 0)), str(bloco.get('hm', 0))]
                    for sub_i, val in enumerate(vals):
                        p_v = row.cells[c_idx + sub_i].paragraphs[0]
                        p_v.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        r_v = p_v.add_run(val)
                        aplicar_fonte_times(r_v, pt_size=7, bold=(sub_i == 2 or f_type == 'neutral'))

            if f_type == 'neutral':
                for cell in row.cells:
                    set_cell_shading(cell, 'F1F5F9')
            elif f_type == 'success':
                for cell in row.cells:
                    set_cell_shading(cell, 'DCFCE7')

        doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # TABELA 4: Relação Nominal dos Alunos e Deliberação do Conselho
    p_t4_tit = doc.add_paragraph()
    p_t4_tit.paragraph_format.space_after = Pt(4)
    r_t4_tit = p_t4_tit.add_run("4. RELAÇÃO NOMINAL DOS ALUNOS E DELIBERAÇÃO DO CONSELHO")
    aplicar_fonte_times(r_t4_tit, pt_size=10, bold=True, color_rgb=RGBColor(0x1e, 0x3a, 0x8a))

    t_acta = doc.add_table(rows=1, cols=5)
    t_acta.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_acta.style = 'Table Grid'
    aplicar_cant_split_tabela(t_acta)

    cab = ['Nº', 'Nome Completo do Aluno', 'Média Final', 'Comportamento', 'Decisão do Conselho']
    for idx, c in enumerate(cab):
        p = t_acta.rows[0].cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(c)
        aplicar_fonte_times(r, pt_size=8.5, bold=True)
        set_cell_shading(t_acta.rows[0].cells[idx], '1E3A8A')
        r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

    for idx, aluno in enumerate(dados_alunos, start=1):
        row = t_acta.add_row()
        row.cells[0].paragraphs[0].add_run(str(aluno.get('numero') or idx))
        row.cells[1].paragraphs[0].add_run(aluno.get('nome', ''))
        row.cells[2].paragraphs[0].add_run(str(aluno.get('media_geral', '-')))
        row.cells[3].paragraphs[0].add_run(str(aluno.get('comportamento', 'B') or 'B'))
        row.cells[4].paragraphs[0].add_run(str(aluno.get('resultado', 'Aprovado')))

        for c_idx, cell in enumerate(row.cells):
            p = cell.paragraphs[0]
            if c_idx != 1:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                aplicar_fonte_times(r, pt_size=8)

    doc.add_paragraph().paragraph_format.space_after = Pt(14)

    # Assinaturas Oficiais dos Membros do Conselho
    pres_final = p1_s if p1_s != '____________________' else (presidente or 'Presidente da Sessão')
    dir_turma_final = dt_turma if dt_turma != '____________________' else 'Director de Turma'

    t_sig = doc.add_table(rows=2, cols=3)
    t_sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    aplicar_cant_split_tabela(t_sig)

    cabs_sig = ["O Presidente do Conselho", "O Secretário do Conselho", "O Director de Turma"]
    for c_i, c_txt in enumerate(cabs_sig):
        p = t_sig.rows[0].cells[c_i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(c_txt)
        aplicar_fonte_times(r, pt_size=8.5, bold=True)

    vals_sig = [f"\n_____________________________\n{pres_final}", "\n_____________________________\nSecretário(a) Designado(a)", f"\n_____________________________\n{dir_turma_final}"]
    for c_i, v_txt in enumerate(vals_sig):
        p = t_sig.rows[1].cells[c_i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(v_txt)
        aplicar_fonte_times(r, pt_size=8.5)

    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 6. FICHA DO ALUNO (VERTICAL) ====================

def inserir_conteudo_ficha_docx(doc, aluno, escola):
    from common.utils.avaliacoes_mocambique import obter_disciplinas_plano_curricular

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.9)

    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=12, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run(f"{_obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()}")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(10)
    r_tit = p_tit.add_run("FICHA BIOGRÁFICA DO ALUNO")
    aplicar_fonte_times(r_tit, pt_size=12, bold=True)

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

    # 1. Tabela com campos biográficos
    table = doc.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    aplicar_cant_split_tabela(table)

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

    for label, val in campos:
        row = table.add_row()
        p0 = row.cells[0].paragraphs[0]
        r0 = p0.add_run(label)
        aplicar_fonte_times(r0, pt_size=9.5, bold=True)
        set_cell_shading(row.cells[0], 'F8FAFC')

        p1 = row.cells[1].paragraphs[0]
        r1 = p1.add_run(str(val))
        aplicar_fonte_times(r1, pt_size=9.5)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # 2. Tabela de Disciplinas do Plano Curricular
    p_sec = doc.add_paragraph()
    p_sec.paragraph_format.space_after = Pt(4)
    r_sec = p_sec.add_run(f"PLANO CURRICULAR & DISCIPLINAS ({str(classe_str).upper()} — {str(area_str).upper()})")
    aplicar_fonte_times(r_sec, pt_size=10, bold=True, color_rgb=RGBColor(0x1e, 0x3a, 0x8a))

    disciplinas = obter_disciplinas_plano_curricular(aluno, escola)
    t_disc = doc.add_table(rows=1, cols=4)
    t_disc.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_disc.style = 'Table Grid'
    aplicar_cant_split_tabela(t_disc)

    cab_disc = ['Nº', 'Código', 'Disciplina Curricular', 'Carga Horária']
    for idx, c in enumerate(cab_disc):
        p = t_disc.rows[0].cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(c)
        aplicar_fonte_times(r, pt_size=8.5, bold=True)
        set_cell_shading(t_disc.rows[0].cells[idx], '1E3A8A')
        r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

    for d in disciplinas:
        row = t_disc.add_row()
        row.cells[0].paragraphs[0].add_run(str(d.get('numero', '-')))
        row.cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        row.cells[1].paragraphs[0].add_run(str(d.get('codigo', '-')))
        row.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        row.cells[2].paragraphs[0].add_run(str(d.get('nome', '-')))
        row.cells[3].paragraphs[0].add_run(str(d.get('carga', '-')))
        row.cells[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

        for c_idx, cell in enumerate(row.cells):
            for r in cell.paragraphs[0].runs:
                aplicar_fonte_times(r, pt_size=8)

    doc.add_paragraph().paragraph_format.space_after = Pt(14)

    # 3. Assinaturas Oficiais
    t_sig = doc.add_table(rows=2, cols=2)
    t_sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    aplicar_cant_split_tabela(t_sig)

    p_s0 = t_sig.rows[0].cells[0].paragraphs[0]
    p_s0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_s0 = p_s0.add_run("A Secretaria Escolar")
    aplicar_fonte_times(r_s0, pt_size=9, bold=True)

    p_s1 = t_sig.rows[0].cells[1].paragraphs[0]
    p_s1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_s1 = p_s1.add_run("O Aluno / Encarregado de Educação")
    aplicar_fonte_times(r_s1, pt_size=9, bold=True)

    p_v0 = t_sig.rows[1].cells[0].paragraphs[0]
    p_v0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_v0 = p_v0.add_run("\n__________________________________")
    aplicar_fonte_times(r_v0, pt_size=9)

    p_v1 = t_sig.rows[1].cells[1].paragraphs[0]
    p_v1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_v1 = p_v1.add_run("\n__________________________________")
    aplicar_fonte_times(r_v1, pt_size=9)


@documento('ficha')
def gerar_ficha_docx(aluno, escola, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.55)
    inserir_conteudo_ficha_docx(doc, aluno, escola)
    buffer = io.BytesIO()
    # A ficha biográfica tem de caber numa única página A4: passagem compacta após a padronização global
    finalizar_formatacao_documento_docx(doc)
    compactar_documento_docx(doc, tamanho_pt=10, espacamento=1.0)
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==================== 7. RECIBO DE PAGAMENTO (VERTICAL) ====================

def inserir_conteudo_recibo_docx(doc, pagamento, escola):
    from .numero_extenso import formatar_valor_com_extenso
    status_raw = str(getattr(pagamento, 'status', '')).upper().strip()
    valor_pago_val = float(getattr(pagamento, 'valor_pago', 0) or 0)
    tem_data_pag = bool(getattr(pagamento, 'data_pagamento', None))
    is_pago = (status_raw == 'PAGO') and (tem_data_pag or valor_pago_val > 0)

    nome_escola = getattr(escola, 'nome', 'Instituição de Ensino')
    provincia = getattr(escola, 'provincia', '') or 'Inhambane'
    distrito = getattr(escola, 'distrito', '') or 'Massinga'

    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.7)

    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(1)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=11, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(1)
    r2 = p2.add_run("MINISTÉRIO DA EDUCAÇÃO E CULTURA")
    aplicar_fonte_times(r2, pt_size=10, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(1)
    r3 = p3.add_run(f"GOVERNO DA PROVÍNCIA DE {provincia.upper()} — SDEJT DE {distrito.upper()}")
    aplicar_fonte_times(r3, pt_size=9.5, bold=False)

    p_esc = doc.add_paragraph()
    p_esc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_esc.paragraph_format.space_after = Pt(4)
    r_esc = p_esc.add_run(nome_escola.upper())
    aplicar_fonte_times(r_esc, pt_size=11, bold=True)

    from apps.pagamentos.numeracao import numero_do_documento
    _, num_rec = numero_do_documento(pagamento)   # Recibo REC-AAAA-NNNNN (pago) ou Guia GC-AAAA-NNNNN (por pagar)
    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_before = Pt(2)
    p_tit.paragraph_format.space_after = Pt(3)
    if is_pago:
        r_tit = p_tit.add_run(f"RECIBO DE PAGAMENTO OFICIAL — {num_rec}")
    else:
        r_tit = p_tit.add_run(f"GUIA DE COBRANÇA (NÃO PAGO) — {num_rec}")
    aplicar_fonte_times(r_tit, pt_size=11, bold=True)

    # Banner de Estado
    p_ban = doc.add_paragraph()
    p_ban.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ban.paragraph_format.space_after = Pt(6)
    if is_pago:
        r_ban = p_ban.add_run("[ SITUAÇÃO: PAGO / LIQUIDADO COM SUCESSO ]")
        aplicar_fonte_times(r_ban, pt_size=10, bold=True, color_rgb=(21, 128, 61))
    else:
        r_ban = p_ban.add_run("[ ATENÇÃO: NÃO PAGO — PENDENTE DE LIQUIDAÇÃO ]")
        aplicar_fonte_times(r_ban, pt_size=10, bold=True, color_rgb=(185, 28, 28))

    # Tabela compacta de 4 colunas para caber rigorosamente em uma única página A4
    table = doc.add_table(rows=0, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    aplicar_cant_split_tabela(table)

    aluno = getattr(pagamento, 'aluno', None)
    grupos = []
    nome_aluno = f"{aluno.nome} {getattr(aluno, 'apelido', '') or ''}".strip().upper() if aluno else '---'
    matricula = aluno.matricula if aluno else '---'
    turma_nome = aluno.turma.nome if aluno and aluno.turma else '---'
    grau_ano = getattr(aluno.turma, 'grau_ano', '') if aluno and aluno.turma else ''
    turma_completa = f"{turma_nome} ({grau_ano})" if grau_ano else turma_nome
    if aluno:
        from apps.alunos.inscricao import disciplinas_por_area, nomes_das_areas
        grupos = disciplinas_por_area(aluno, escola)
        turma_completa += f' · Secção/Área: {nomes_das_areas(grupos)}' if grupos else sufixo_area(aluno)
    turno_sala = f"{getattr(aluno.turma, 'turno', '---')} / Sala: {getattr(aluno.turma, 'sala', '---')}" if aluno and aluno.turma else '---'
    encarregado = (aluno.nome_responsavel or aluno.pai or aluno.mae or '---') if aluno else '---'

    valor_cobrado_str = formatar_valor_com_extenso(pagamento.valor, 'MZN')
    if is_pago:
        val_liq = getattr(pagamento, 'valor_pago', None) or pagamento.valor
        valor_liq = formatar_valor_com_extenso(val_liq, 'MZN')
        estado_txt = "PAGO"
        metodo_txt = str(getattr(pagamento, 'metodo_pagamento', None) or '---')
        data_conf_txt = str(getattr(pagamento, 'data_pagamento', None) or pagamento.created_at)[:10]
    else:
        valor_liq = "0 MZN (Zero meticais) — Aguardando Liquidação"
        estado_txt = "NÃO PAGO"
        metodo_txt = "Pendente de Liquidação"
        data_conf_txt = "Aguardando Confirmação"

    linhas_dados = [
        [("Nome do Aluno:", True), (nome_aluno, True),
         ("Matrícula do Aluno:", True), (matricula, False)],
        [("Turma / Classe:", True), (turma_completa, False),
         ("Turno / Instalações:", True), (turno_sala, False)],
        [("Encarregado de Educação:", True), (encarregado, False),
         ("Mês de Referência:", True), (str(getattr(pagamento, 'mes_referencia', '---') or '---'), False)],
        [("Descrição do Serviço:", True), (getattr(pagamento, 'descricao', 'Mensalidade / Propina') or 'Mensalidade / Propina', False),
         ("Forma de Pagamento:", True), (metodo_txt, False)],
        [("Data de Vencimento:", True), (str(getattr(pagamento, 'data_vencimento', '---') or '---')[:10], False),
         ("Data de Confirmação:", True), (data_conf_txt, False)],
        [("Situação / Estado:", True), (estado_txt, True),
         ("Nº do Recibo:" if is_pago else "Nº da Guia:", True), (num_rec, True)],
        [("Valor Total Cobrado:", True), (valor_cobrado_str, True)],
        [("Valor Liquidado:", True), (valor_liq, True)]
    ]
    from apps.pagamentos.referencias import tipo_da_referencia
    if aluno and tipo_da_referencia(getattr(pagamento, 'mes_referencia', '')) == 'MATRICULA':
        linhas_dados += [[(f"Disciplinas ({sigla}):", True), (', '.join(nomes), False)] for sigla, nomes in grupos]

    for item in linhas_dados:
        row = table.add_row()
        if len(item) == 4:
            for col_idx in range(4):
                lbl, is_bold = item[col_idx]
                cell = row.cells[col_idx]
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
                r = p.add_run(str(lbl))
                if col_idx in (0, 2):
                    aplicar_fonte_times(r, pt_size=9.5, bold=True)
                elif lbl == 'PAGO':
                    aplicar_fonte_times(r, pt_size=9.5, bold=True, color_rgb=(21, 128, 61))
                elif lbl == 'NÃO PAGO':
                    aplicar_fonte_times(r, pt_size=9.5, bold=True, color_rgb=(185, 28, 28))
                else:
                    aplicar_fonte_times(r, pt_size=9.5, bold=is_bold)
        elif len(item) == 2:
            lbl, _ = item[0]
            val, is_bold = item[1]
            p0 = row.cells[0].paragraphs[0]
            p0.paragraph_format.space_before = Pt(1)
            p0.paragraph_format.space_after = Pt(1)
            r0 = p0.add_run(str(lbl))
            aplicar_fonte_times(r0, pt_size=9.5, bold=True)

            merged_cell = row.cells[1].merge(row.cells[3])
            p1 = merged_cell.paragraphs[0]
            p1.paragraph_format.space_before = Pt(1)
            p1.paragraph_format.space_after = Pt(1)
            r1 = p1.add_run(str(val))
            if 'Aguardando Liquidação' in str(val):
                aplicar_fonte_times(r1, pt_size=9.5, bold=True, color_rgb=(185, 28, 28))
            else:
                aplicar_fonte_times(r1, pt_size=9.5, bold=is_bold)

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(0)
    p_sp.paragraph_format.space_after = Pt(4)

    # Aviso no rodapé
    p_av = doc.add_paragraph()
    p_av.paragraph_format.space_after = Pt(6)
    if not is_pago:
        r_av = p_av.add_run("AVISO: Esta guia de cobrança indica expressamente NÃO PAGO. Não é recibo nem confere quitação de dívida: o recibo só é emitido depois da liquidação e confirmação do pagamento no sistema.")
        aplicar_fonte_times(r_av, pt_size=8.5, italic=True, color_rgb=(185, 28, 28))
    else:
        r_av = p_av.add_run("COMPROVATIVO DE QUITAÇÃO: Certifica-se que o valor indicado foi devidamente liquidado e confirmado no sistema oficial SIGEIMA.")
        aplicar_fonte_times(r_av, pt_size=8.5, italic=True, color_rgb=(21, 128, 61))

    # Carimbo temporal
    carimbo_dt = datetime.datetime.now().strftime('%d/%m/%Y às %H:%M:%S')
    p_auth = doc.add_paragraph()
    p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_auth.paragraph_format.space_after = Pt(10)
    r_auth = p_auth.add_run(f"Processado por Computador aos {carimbo_dt} | Autenticação Digital SIGEIMA")
    aplicar_fonte_times(r_auth, pt_size=8, italic=True)

    p_ass = doc.add_paragraph()
    p_ass.alignment = WD_ALIGN_PARAGRAPH.CENTER
    chefe = assinantes_da_escola(escola)['chefe_nome']   # por baixo do traço; sem registo, nada
    r_ass = p_ass.add_run("A Secretaria Escolar\n\n__________________________________\n"
                          + (f"{chefe}\n" if chefe else "") + "Assinatura e Carimbo Oficial")
    aplicar_fonte_times(r_ass, pt_size=9.5)


@documento('recibo')
def gerar_recibo_docx(pagamento, escola, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.65)
    inserir_conteudo_recibo_docx(doc, pagamento, escola)
    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ==================== 8. CADERNETA DO PROFESSOR (DOCX HORIZONTAL) ====================

@documento('caderneta')
def gerar_caderneta_docx(caderneta_data: dict, orientacao='landscape') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.35)

    escola_info = caderneta_data.get('escola') or {}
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

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola_info, largura_pol=0.8)

    # Cabeçalho Institucional Oficial
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(1)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE — MINISTÉRIO DA EDUCAÇÃO E CULTURA")
    aplicar_fonte_times(r1, pt_size=10.5, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(1)
    r2 = p2.add_run(f"DIRECÇÃO PROVINCIAL DA EDUCAÇÃO — {prov.upper()} | SDEJT DE {dist.upper()} — {esc_nome}")
    aplicar_fonte_times(r2, pt_size=9.5, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(1)
    r3 = p3.add_run(f"CADERNETA DE AVALIAÇÃO CONTÍNUA DO PROFESSOR — DISCIPLINA: {disc_nome} ({disc_cod})")
    aplicar_fonte_times(r3, pt_size=10, bold=True)

    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p4.paragraph_format.space_after = Pt(4)
    r4 = p4.add_run(
        f"Ano Lectivo: {ano_letivo} | Classe: {grau_ano} | Turma: {turma_nome} | Turno: {turno} | Sala: {sala} | "
        f"Efectivo: H={ef_h}, M={ef_m}, HM={ef_tot} | Docente: {prof_nome} ({prof_tel}) | DT: {dt_nome}"
    )
    aplicar_fonte_times(r4, pt_size=8.0)

    # 28 colunas
    headers = [
        'Nº', 'Nome Completo do Aluno', 'Gén',
        '1º 1ªA', '1º 2ªA', '1º 3ªA', '1º MAP', '1º MAS', '1º AT', '1º MT', '1º Cp',
        '2º 1ªA', '2º 2ªA', '2º 3ªA', '2º MAP', '2º MAS', '2º AT', '2º MT', '2º Cp',
        '3º 1ªA', '3º 2ªA', '3º 3ªA', '3º MAP', '3º MAS', '3º AT', '3º MT', '3º Cp',
        'MFD', 'Falt. 1ºT', 'Falt. 2ºT', 'Falt. 3ºT', 'Falt. Tot'
    ]
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = 'Table Grid'
    aplicar_cant_split_tabela(t)

    for c_i, h in enumerate(headers):
        p = t.rows[0].cells[c_i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        aplicar_fonte_times(r, pt_size=6.0, bold=True)
        set_cell_shading(t.rows[0].cells[c_i], '1E3A8A')
        r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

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

    for idx, al in enumerate(alunos, start=1):
        row = t.add_row()
        t1 = al.get('t1') or {}
        t2 = al.get('t2') or {}
        t3 = al.get('t3') or {}
        nome_c = f"{al.get('nome') or ''} {al.get('apelido') or ''}".strip()
        vals = [
            str(al.get('numero') or idx),
            nome_c,
            str(al.get('genero') or 'M'),
            fmt_n(t1.get('t1')), fmt_n(t1.get('t2')), fmt_n(t1.get('t3')), fmt_n(t1.get('map')), fmt_n(t1.get('mas')), fmt_n(t1.get('at')), fmt_m(t1.get('mt')), str(t1.get('comportamento') or '-'),
            fmt_n(t2.get('t1')), fmt_n(t2.get('t2')), fmt_n(t2.get('t3')), fmt_n(t2.get('map')), fmt_n(t2.get('mas')), fmt_n(t2.get('at')), fmt_m(t2.get('mt')), str(t2.get('comportamento') or '-'),
            fmt_n(t3.get('t1')), fmt_n(t3.get('t2')), fmt_n(t3.get('t3')), fmt_n(t3.get('map')), fmt_n(t3.get('mas')), fmt_n(t3.get('at')), fmt_m(t3.get('mt')), str(t3.get('comportamento') or '-'),
            fmt_m(al.get('mfd')),
            str(t1.get('faltas') or 0), str(t2.get('faltas') or 0), str(t3.get('faltas') or 0),
            str(al.get('faltas_total') or 0)
        ]
        for c_i, v in enumerate(vals):
            p = row.cells[c_i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_i == 1 else WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(v)
            is_bold = (c_i in (9, 17, 25, 27, 31))
            aplicar_fonte_times(r, pt_size=6.0, bold=is_bold)
            if 3 <= c_i <= 27 and c_i not in (10, 18, 26):
                try:
                    if float(v) < limite_positiva():
                        r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)
                except (ValueError, TypeError):
                    pass
            if c_i in (9, 17, 25, 27):
                set_cell_shading(row.cells[c_i], 'F8FAFC')

    stat_cols = [
        't1_t1', 't1_t2', 't1_t3', 't1_map', 't1_mas', 't1_at', 't1_mt', None,
        't2_t1', 't2_t2', 't2_t3', 't2_map', 't2_mas', 't2_at', 't2_mt', None,
        't3_t1', 't3_t2', 't3_t3', 't3_map', 't3_mas', 't3_at', 't3_mt', None,
        'mfd'
    ]

    def _v_doc(col_k, getter, default='-'):
        if not col_k or col_k not in estatisticas:
            return default
        col_st = estatisticas[col_k]
        if (col_st.get('avaliados') or {}).get('total', 0) == 0:
            return default
        return getter(col_st)

    # 1. Linha: Parametro estatistico
    r_hdr = t.add_row()
    r_hdr.cells[0].merge(r_hdr.cells[31])
    p_hdr = r_hdr.cells[0].paragraphs[0]
    p_hdr.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r_run = p_hdr.add_run("Parametro estatistico")
    aplicar_fonte_times(r_run, pt_size=6.5, bold=True)
    set_cell_shading(r_hdr.cells[0], 'E2E8F0')

    # Helper para adicionar linhas estatísticas
    def add_stat_block(lbl, sub_gen, data_vals, text_color=None, bg_color=None, bold=False):
        row = t.add_row()
        row.cells[0].merge(row.cells[1])
        p0 = row.cells[0].paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r0 = p0.add_run(lbl)
        aplicar_fonte_times(r0, pt_size=6.0, bold=True)
        if text_color:
            r0.font.color.rgb = text_color

        p2 = row.cells[2].paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r2 = p2.add_run(sub_gen)
        aplicar_fonte_times(r2, pt_size=6.0, bold=bold)
        if text_color:
            r2.font.color.rgb = text_color

        for c_idx, val in enumerate(data_vals, start=3):
            p = row.cells[c_idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(val))
            aplicar_fonte_times(r, pt_size=6.0, bold=bold)
            if text_color:
                r.font.color.rgb = text_color

        if bg_color:
            for c_i in range(len(row.cells)):
                set_cell_shading(row.cells[c_i], bg_color)

    COLOR_GREEN = RGBColor(0x05, 0x96, 0x69)
    COLOR_RED = RGBColor(0xDC, 0x26, 0x26)

    # 2. Avaliados (M, F, M+F)
    add_stat_block("Avaliados", "M", [_v_doc(k, lambda s: (s.get('avaliados') or {}).get('h', 0)) for k in stat_cols])
    add_stat_block("", "F", [_v_doc(k, lambda s: (s.get('avaliados') or {}).get('m', 0)) for k in stat_cols])
    add_stat_block("", "M+F", [_v_doc(k, lambda s: (s.get('avaliados') or {}).get('total', 0)) for k in stat_cols], bg_color='E5E7EB', bold=True)

    # 3. Positivos (M, F, M+F)
    add_stat_block("Positivos", "M", [_v_doc(k, lambda s: (s.get('positivas') or {}).get('h', 0)) for k in stat_cols], text_color=COLOR_GREEN)
    add_stat_block("", "F", [_v_doc(k, lambda s: (s.get('positivas') or {}).get('m', 0)) for k in stat_cols], text_color=COLOR_GREEN)
    add_stat_block("", "M+F", [_v_doc(k, lambda s: (s.get('positivas') or {}).get('total', 0)) for k in stat_cols], text_color=COLOR_GREEN, bg_color='D1FAE5', bold=True)

    # 4. % Positivos (M, F, M+F)
    add_stat_block("% Positivos", "M", [_v_doc(k, lambda s: f"{(s.get('positivas') or {}).get('pctH', 0)}%") for k in stat_cols], text_color=COLOR_GREEN)
    add_stat_block("", "F", [_v_doc(k, lambda s: f"{(s.get('positivas') or {}).get('pctM', 0)}%") for k in stat_cols], text_color=COLOR_GREEN)
    add_stat_block("", "M+F", [_v_doc(k, lambda s: f"{(s.get('positivas') or {}).get('pct', 0)}%") for k in stat_cols], text_color=COLOR_GREEN, bg_color='D1FAE5', bold=True)

    # 5. Negativos (M, F, M+F)
    add_stat_block("Negativos", "M", [_v_doc(k, lambda s: (s.get('negativas') or {}).get('h', 0)) for k in stat_cols], text_color=COLOR_RED)
    add_stat_block("", "F", [_v_doc(k, lambda s: (s.get('negativas') or {}).get('m', 0)) for k in stat_cols], text_color=COLOR_RED)
    add_stat_block("", "M+F", [_v_doc(k, lambda s: (s.get('negativas') or {}).get('total', 0)) for k in stat_cols], text_color=COLOR_RED, bg_color='FEE2E2', bold=True)

    # 6. % Negativos (M, F, M+F)
    add_stat_block("% Negativos", "M", [_v_doc(k, lambda s: f"{(s.get('negativas') or {}).get('pctH', 0)}%") for k in stat_cols], text_color=COLOR_RED)
    add_stat_block("", "F", [_v_doc(k, lambda s: f"{(s.get('negativas') or {}).get('pctM', 0)}%") for k in stat_cols], text_color=COLOR_RED)
    add_stat_block("", "M+F", [_v_doc(k, lambda s: f"{(s.get('negativas') or {}).get('pct', 0)}%") for k in stat_cols], text_color=COLOR_RED, bg_color='FEE2E2', bold=True)

    # 7. Faixas
    def add_single_row_stat(lbl, data_vals, bg_color=None, bold=True):
        row = t.add_row()
        row.cells[0].merge(row.cells[2])
        p0 = row.cells[0].paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r0 = p0.add_run(lbl)
        aplicar_fonte_times(r0, pt_size=6.0, bold=bold)

        for c_idx, val in enumerate(data_vals, start=3):
            p = row.cells[c_idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(val))
            aplicar_fonte_times(r, pt_size=6.0, bold=bold)

        if bg_color:
            for c_i in range(len(row.cells)):
                set_cell_shading(row.cells[c_i], bg_color)

    faixas_defs = [
        ('0 a 9,4', 'f0_94'),
        ('9,5 a 13,4', 'f95_134'),
        ('13,5 a 16,4', 'f135_164'),
        ('16,5 a 18,4', 'f165_184'),
        ('18,5 a 20', 'f185_20'),
    ]
    for f_lbl, f_prop in faixas_defs:
        add_single_row_stat(f_lbl, [_v_doc(k, lambda s: ((s.get('faixas') or {}).get(f_prop) or {}).get('total', 0)) for k in stat_cols])

    # 8. Média da Coluna
    add_single_row_stat("Média da Coluna", [_v_doc(k, lambda s: s.get('media', 0)) for k in stat_cols], bg_color='DBEAFE', bold=True)

    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ==================== 9. EMISSÃO EM LOTE DA TURMA (DOCX) ====================

def inserir_conteudo_mapa_lote_docx(doc, turma, escola, tipo_documento, alunos_documentos):
    prov = (getattr(escola, 'provincia', 'Inhambane') or 'Inhambane').upper()
    dist = (getattr(escola, 'distrito', 'Massinga') or 'Massinga').upper()
    escola_nome = _obter_campo_escola(escola, 'nome', 'Escola Secundária').upper()

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, escola, largura_pol=0.9)

    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=12, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run(f"GOVERNO DA PROVÍNCIA DE {prov} — DISTRITO DE {dist}")
    aplicar_fonte_times(r2, pt_size=10, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(2)
    r3 = p3.add_run(escola_nome)
    aplicar_fonte_times(r3, pt_size=11, bold=True)

    tipo_label = {
        'BOLETIM': 'BOLETINS DE APROVEITAMENTO',
        'DECLARACAO': 'DECLARAÇÕES COM NOTAS',
        'CERTIFICADO': 'CERTIFICADOS DE HABILITAÇÕES',
        'FICHA': 'FICHAS BIOGRÁFICAS DOS ALUNOS',
        'RECIBO': 'RECIBOS DE PAGAMENTO / MENSALIDADES'
    }.get(tipo_documento.upper(), tipo_documento.upper())

    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(2)
    r_tit = p_tit.add_run(f"MAPA OFICIAL DE EMISSÃO EM LOTE DE {tipo_label}")
    aplicar_fonte_times(r_tit, pt_size=12, bold=True)

    ano_val = getattr(turma, 'ano_letivo', None) or '2026'
    turno_val = getattr(turma, 'turno', 'Diurno') or 'Diurno'
    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(8)
    r_sub = p_sub.add_run(f"Turma: {turma.nome} | Grau: {turma.grau_ano} | Turno: {turno_val} | Ano Lectivo: {ano_val} | Total Emitido: {len(alunos_documentos)} alunos")
    aplicar_fonte_times(r_sub, pt_size=9.5, italic=True)

    e_recibo = tipo_documento.upper() == 'RECIBO'
    if e_recibo:
        headers = ['Nº', 'Nome Completo do Aluno', 'Matrícula', 'Nº do Recibo', 'Estado do Pagamento']
    else:
        headers = ['Nº', 'Nome Completo do Aluno', 'Matrícula', 'Média Global', 'Situação Pedagógica']
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = 'Table Grid'
    aplicar_cant_split_tabela(t)

    for c_i, h in enumerate(headers):
        p = t.rows[0].cells[c_i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        aplicar_fonte_times(r, pt_size=9, bold=True)
        set_cell_shading(t.rows[0].cells[c_i], '1E3A8A')
        r.font.color.rgb = RGBColor(0xff, 0xff, 0xff)

    def _sanitizar_texto_situacao_docx(sit_val):
        if isinstance(sit_val, dict):
            return str(sit_val.get('resultado') or sit_val.get('situacao') or sit_val.get('siglaResultado') or sit_val.get('motivo') or 'Pendente').strip()
        if sit_val is None:
            return 'Pendente'
        return str(sit_val).strip()

    def _sanitizar_texto_media_docx(med_val):
        if isinstance(med_val, dict):
            return str(med_val.get('mediaGeral') or med_val.get('mediaGlobal') or '-').strip()
        if med_val is None:
            return '-'
        return str(med_val).strip()

    for idx, doc_item in enumerate(alunos_documentos, start=1):
        row = t.add_row()
        al_info = doc_item.get('aluno') or {}
        nome = al_info.get('nomeCompleto') or al_info.get('nome') or 'Aluno'
        mat = al_info.get('matricula') or '-'
        if e_recibo:
            med = str(doc_item.get('reciboNumero') or '-')
        else:
            med = _sanitizar_texto_media_docx(doc_item.get('mediaGlobal') or doc_item.get('mediaGeral'))
        sit = _sanitizar_texto_situacao_docx(doc_item.get('situacaoGlobal') or doc_item.get('resultadoFinal'))
        vals = [str(idx), str(nome), str(mat), str(med), str(sit)]
        for c_i, v in enumerate(vals):
            p = row.cells[c_i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_i == 1 else WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(v)
            is_bold = (c_i in (3, 4))
            col_color = None
            if c_i == 4:
                sit_lower = str(sit).strip().lower()
                if any(k in sit_lower for k in ('reprovado', 'rep', 'r', 'excluído', 'excluido', 'não ap', 'nao ap')):
                    col_color = RGBColor(220, 38, 38)
                elif 'pend' in sit_lower:
                    col_color = RGBColor(217, 119, 6)
                else:
                    col_color = RGBColor(22, 101, 52)
            aplicar_fonte_times(r, pt_size=8.5, bold=is_bold, color_rgb=col_color)

    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    # Assinaturas
    t_sig = doc.add_table(rows=2, cols=2)
    t_sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    aplicar_cant_split_tabela(t_sig)

    p_s0 = t_sig.rows[0].cells[0].paragraphs[0]
    p_s0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_s0 = p_s0.add_run("O Director de Turma")
    aplicar_fonte_times(r_s0, pt_size=9.5, bold=True)

    p_s1 = t_sig.rows[0].cells[1].paragraphs[0]
    p_s1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_s1 = p_s1.add_run("A Direcção da Escola")
    aplicar_fonte_times(r_s1, pt_size=9.5, bold=True)

    p_v0 = t_sig.rows[1].cells[0].paragraphs[0]
    p_v0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_v0 = p_v0.add_run("\n\n____________________________________")
    aplicar_fonte_times(r_v0, pt_size=9.5)

    p_v1 = t_sig.rows[1].cells[1].paragraphs[0]
    p_v1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_v1 = p_v1.add_run("\n\n____________________________________")
    aplicar_fonte_times(r_v1, pt_size=9.5)


def inserir_documento_individual_docx(doc, tipo_documento, doc_item, turma, escola):
    aluno_obj = doc_item.get('_aluno_obj')
    ano_letivo = getattr(turma, 'ano_letivo', 2026) or 2026
    tipo = tipo_documento.upper()

    if tipo == 'BOLETIM':
        notas_disc = doc_item.get('disciplinas') or doc_item.get('_dados_disc') or []
        inserir_conteudo_boletim_docx(doc, aluno_obj, escola, ano_letivo, notas_disc)
    elif tipo == 'DECLARACAO':
        notas_disc = doc_item.get('disciplinas') or doc_item.get('_dados_disc') or []
        med = doc_item.get('mediaGlobal') or doc_item.get('mediaGeral')
        inserir_conteudo_declaracao_docx(doc, aluno_obj, escola, ano_letivo, notas_disc, media_global=med)
    elif tipo == 'CERTIFICADO':
        notas_disc = doc_item.get('disciplinas') or doc_item.get('_dados_disc') or []
        med = doc_item.get('mediaGlobal') or doc_item.get('mediaGeral')
        inserir_conteudo_certificado_docx(doc, aluno_obj, escola, doc_item.get('anoConclusao') or ano_letivo,
                                          notas_disc, media_global=med)
    elif tipo == 'FICHA':
        inserir_conteudo_ficha_docx(doc, aluno_obj, escola)
    elif tipo == 'RECIBO':
        # Recibo de propina: só o pagamento real registado (nunca dados inventados nem boletim).
        pagamento_obj = doc_item.get('_pagamento_obj')
        if not pagamento_obj:
            return False
        inserir_conteudo_recibo_docx(doc, pagamento_obj, escola)
    return True


@documento('lista', por_argumento='tipo_documento')
def gerar_lote_mapa_docx(turma, escola, tipo_documento, alunos_documentos, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.55)
    inserir_conteudo_mapa_lote_docx(doc, turma, escola, tipo_documento, alunos_documentos)
    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()


def gerar_documento_individual_docx(tipo_documento, doc_info, turma, escola, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.55)
    inserir_documento_individual_docx(doc, tipo_documento, doc_info, turma, escola)
    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()


@documento('lista', por_argumento='tipo_documento')
def gerar_lote_docx(turma, escola, tipo_documento, alunos_documentos, orientacao='portrait') -> bytes:
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.55)

    # 1. Página 1: Mapa Oficial de Emissão em Lote
    inserir_conteudo_mapa_lote_docx(doc, turma, escola, tipo_documento, alunos_documentos)

    # 2. Páginas 2..N: Documentos Oficiais Individuais de Cada Aluno
    for doc_item in alunos_documentos:
        if tipo_documento.upper() == 'RECIBO' and not doc_item.get('_pagamento_obj'):
            continue  # recibo só para pagamentos reais
        doc.add_page_break()
        inserir_documento_individual_docx(doc, tipo_documento, doc_item, turma, escola)

    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ==================== PAUTA OFICIAL DE EXAMES (WORD / DOCX) ====================

@documento('pauta')
def gerar_pauta_exames_docx(dados_pauta, escola, ano_letivo='2026', orientacao='landscape') -> bytes:
    """
    Gera o documento oficial da Pauta de Exames em formato Word (.docx)
    fiel ao modelo oficial do MEC em orientação Horizontal (Landscape)
    respeitando a padronização mandatória Times New Roman 12, espaçamento 1,5.
    """
    doc = docx.Document()
    configurar_secao_pagina(doc, orientacao=orientacao, margem_pol=0.4)

    esc_obj = escola or dados_pauta.get('escola', {})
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

    turma_info = dados_pauta.get('turma', {})
    turma_nome = turma_info.get('nome', 'Turma')
    grau_ano = turma_info.get('grau_ano', '10ª Classe')
    area_nome = turma_info.get('area', '')

    # Logótipo Oficial Escolhido pela Instituição
    inserir_logo_cabecalho_docx(doc, esc_obj, largura_pol=0.85)

    # Cabeçalho da República
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_after = Pt(2)
    r1 = p1.add_run("REPÚBLICA DE MOÇAMBIQUE")
    aplicar_fonte_times(r1, pt_size=12, bold=True)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(2)
    r2 = p2.add_run("MINISTÉRIO DA EDUCAÇÃO E CULTURA")
    aplicar_fonte_times(r2, pt_size=11, bold=True)

    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p3.paragraph_format.space_after = Pt(2)
    r3 = p3.add_run(f"GOVERNO DA PROVÍNCIA DE {prov_str.upper()} — SDEJT DE {dist_str.upper()}")
    aplicar_fonte_times(r3, pt_size=10, bold=False)

    p_esc = doc.add_paragraph()
    p_esc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_esc.paragraph_format.space_after = Pt(4)
    r_esc = p_esc.add_run(esc_nome_clean.upper())
    aplicar_fonte_times(r_esc, pt_size=12, bold=True)

    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(4)
    r_tit = p_tit.add_run(f"PAUTA OFICIAL DE EXAMES — ANO LECTIVO {ano_letivo}")
    aplicar_fonte_times(r_tit, pt_size=12, bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(8)
    area_desc = f" | Área/Secção: {area_nome}" if area_nome else ""
    r_sub = p_sub.add_run(f"Classe: {grau_ano}{area_desc} | Turma: {turma_nome}")
    aplicar_fonte_times(r_sub, pt_size=10, italic=True)

    disciplinas_com_exame = dados_pauta.get('disciplinas_com_exame', [])
    disciplinas_sem_exame = dados_pauta.get('disciplinas_sem_exame', [])
    alunos = dados_pauta.get('alunos', [])

    # Construir tabela
    # Total de colunas = 5 fixas + len(com_exame)*4 + len(sem_exame)*1 + 3 resultado
    num_cols = 5 + (len(disciplinas_com_exame) * 4) + (len(disciplinas_sem_exame) * 1) + 3
    table = doc.add_table(rows=2, cols=num_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    aplicar_cant_split_tabela(table)

    # Linha 0 e 1 de cabeçalho
    # Colunas fixas 0 a 4
    hdr_fixos = ['Nº', 'Nº Cand.', 'Nome do Aluno', 'Gén.', 'Turma']
    for idx_c, nome_c in enumerate(hdr_fixos):
        cell_top = table.cell(0, idx_c)
        cell_bot = table.cell(1, idx_c)
        cell_top.merge(cell_bot)
        cell_top.text = ""
        p = cell_top.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(nome_c)
        aplicar_fonte_times(r, pt_size=9, bold=True)

    from apps.pautas.services import colunas_pauta_exames
    colunas_disc = colunas_pauta_exames(dados_pauta)
    inicios_grupo = []  # 7.ª–9.ª: colunas onde começa CCS / MCN / AP

    curr_col = 5
    for col_d in colunas_disc:
        d = col_d['disc']
        if col_d['inicio_grupo']:
            inicios_grupo.append(curr_col)
        if not col_d['com_exame']:
            d_nome_curto = d['nome'].replace('Língua ', '').replace('Educação ', 'Ed. ')
            cell_top = table.cell(0, curr_col)
            cell_bot = table.cell(1, curr_col)
            cell_top.merge(cell_bot)
            cell_top.text = ""
            p = cell_top.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(d_nome_curto)
            aplicar_fonte_times(r, pt_size=9, bold=True)
            curr_col += 1
            continue
        d_nome_curto = d['nome'].replace('Língua ', '').replace('Educação ', 'Ed. ')
        # Merge colunas de exame na linha 0
        c_start = table.cell(0, curr_col)
        c_end = table.cell(0, curr_col + 3)
        c_start.merge(c_end)
        c_start.text = ""
        p = c_start.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(d_nome_curto)
        aplicar_fonte_times(r, pt_size=9, bold=True)

        sub_labels = ['Freq.', 'Ex. 1ª', 'Ex. 2ª', 'Média']
        for sub_idx, sub_lbl in enumerate(sub_labels):
            cell_sub = table.cell(1, curr_col + sub_idx)
            cell_sub.text = ""
            p_sub = cell_sub.paragraphs[0]
            p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_sub = p_sub.add_run(sub_lbl)
            aplicar_fonte_times(r_sub, pt_size=8, bold=True)

        curr_col += 4

    # RESULTADO FINAL
    c_res_start = table.cell(0, curr_col)
    c_res_end = table.cell(0, curr_col + 2)
    c_res_start.merge(c_res_end)
    c_res_start.text = ""
    p_rf = c_res_start.paragraphs[0]
    p_rf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_rf = p_rf.add_run("RESULTADO FINAL")
    aplicar_fonte_times(r_rf, pt_size=9, bold=True)

    res_sub_labels = ['Resultado', 'MF', 'Secção que Reprovou' if dados_pauta.get('agrupar_por_area') else 'Disc. Reprovou']
    for s_idx, s_lbl in enumerate(res_sub_labels):
        cell_sub = table.cell(1, curr_col + s_idx)
        cell_sub.text = ""
        p_s = cell_sub.paragraphs[0]
        p_s.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_s = p_s.add_run(s_lbl)
        aplicar_fonte_times(r_s, pt_size=8, bold=True)

    # Inserir alunos
    if not alunos:
        row = table.add_row()
        row.cells[0].text = '-'
        row.cells[1].text = '-'
        row.cells[2].text = 'Nenhum aluno registado nesta turma'
        for ci in range(3, num_cols):
            row.cells[ci].text = '-'
    else:
        for idx, aluno in enumerate(alunos, start=1):
            row = table.add_row()
            cells = row.cells
            cells[0].text = str(aluno.get('numero', idx))
            cells[1].text = str(aluno.get('candidato', aluno.get('matricula', '-')))
            cells[2].text = str(aluno.get('nome', ''))
            cells[3].text = str(aluno.get('genero', ''))
            cells[4].text = str(aluno.get('turma', turma_nome))

            c_pos = 5
            disc_map = aluno.get('disciplinas', {})
            for col_d in colunas_disc:
                d = col_d['disc']
                d_data = disc_map.get(d['id']) or {}
                v_freq = d_data.get('frequencia', '-')
                if not col_d['com_exame']:
                    cells[c_pos].text = str(v_freq if v_freq is not None else '-')
                    c_pos += 1
                    continue
                v_e1 = d_data.get('exame_1epoca')
                v_e2 = d_data.get('exame_2epoca')
                v_med = d_data.get('media', '-')

                cells[c_pos].text = str(v_freq if v_freq is not None else '-')
                cells[c_pos + 1].text = str(v_e1 if v_e1 is not None and v_e1 != "" else '-')
                cells[c_pos + 2].text = str(v_e2 if v_e2 is not None and v_e2 != "" else '-')
                cells[c_pos + 3].text = str(v_med if v_med is not None else '-')
                c_pos += 4

            res_info = aluno.get('resultado_final', {})
            res_aprov = str(res_info.get('aprovado', '') or 'Pendente').strip()
            res_mf = res_info.get('mf', '-')
            res_rep = str(res_info.get('disciplinas_reprovou', '---') or '---')

            cells[c_pos].text = res_aprov
            cells[c_pos + 1].text = str(res_mf if res_mf is not None else '-')
            cells[c_pos + 2].text = res_rep

            for ci, c in enumerate(cells):
                if c.paragraphs:
                    p = c.paragraphs[0]
                    if ci != 2:
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for r in p.runs:
                        aplicar_fonte_times(r, pt_size=8.5)

    # Linha carregada entre grupos CCS | MCN | AP (só 1.º Ciclo, 7.ª–9.ª classe)
    if inicios_grupo:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        for r_tab in table.rows:
            for c_g in inicios_grupo:
                tc_pr = r_tab.cells[c_g]._tc.get_or_add_tcPr()
                borders = tc_pr.find(qn('w:tcBorders'))
                if borders is None:
                    borders = OxmlElement('w:tcBorders')
                    tc_pr.append(borders)
                left = OxmlElement('w:left')
                left.set(qn('w:val'), 'single')
                left.set(qn('w:sz'), '24')
                left.set(qn('w:space'), '0')
                left.set(qn('w:color'), '000000')
                borders.append(left)

    doc.add_paragraph()
    p_foot = doc.add_paragraph()
    p_foot.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_foot = p_foot.add_run(f"Documento processado informaticamente pelo SIGEIMA • {datetime.date.today().strftime('%d/%m/%Y')}")
    aplicar_fonte_times(r_foot, pt_size=9, italic=True, color_rgb=RGBColor(100, 100, 100))

    buffer = io.BytesIO()
    salvar_docx_padronizado(doc, buffer)
    buffer.seek(0)
    return buffer.getvalue()


