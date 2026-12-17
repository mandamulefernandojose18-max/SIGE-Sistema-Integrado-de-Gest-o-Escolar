"""A cor da barra de título escolhida pela escola também vale nos ficheiros Excel."""
import io

import openpyxl
import pytest

from apps.documentos.services import folha_resposta_service as fr
from apps.documentos.services import lista_alunos_service as lista
from apps.notas import exames_xlsx
from tests.test_cor_titulo import VERMELHO_ESCURO, _escolher, escolas  # noqa: F401  (escolas é uma fixture)

ORIGEM = '1E3A8A'
NOVA = VERMELHO_ESCURO.lstrip('#').upper()


def _fundos(dados):
    """{cor: nº de células} dos fundos sólidos do livro."""
    wb = openpyxl.load_workbook(io.BytesIO(dados))
    cores = {}
    for ws in wb.worksheets:
        for linha in ws.iter_rows():
            for cel in linha:
                f = cel.fill
                if f is not None and f.fill_type == 'solid':
                    cor = str(f.start_color.rgb)[-6:].upper()
                    cores[cor] = cores.get(cor, 0) + 1
    return cores, wb


def _calendario(escola):
    return exames_xlsx.xlsx_calendario(escola, '2026', [])


def test_sem_escolha_o_cabecalho_do_excel_mantem_o_azul_de_origem(escolas):
    (_, escola), _ = escolas
    cores, _ = _fundos(_calendario(escola))
    assert cores.get(ORIGEM, 0) >= 8 and NOVA not in cores


def test_o_excel_usa_a_cor_escolhida_para_a_lista(escolas):
    (cliente, escola), _ = escolas
    assert _escolher(cliente, lista=VERMELHO_ESCURO).status_code == 200
    escola.refresh_from_db()
    cores, wb = _fundos(_calendario(escola))
    assert cores.get(NOVA, 0) >= 8 and ORIGEM not in cores
    # tudo o que reconhece o cabeçalho pelo azul de origem correu antes da troca: o cabeçalho repete-se nas páginas impressas
    assert wb.worksheets[0].print_title_rows


def test_a_cor_de_um_documento_nao_passa_para_outro_excel(escolas):
    (cliente, escola), _ = escolas
    _escolher(cliente, pauta=VERMELHO_ESCURO)          # a lista continua com a cor de origem
    escola.refresh_from_db()
    cores, _ = _fundos(_calendario(escola))
    assert cores.get(ORIGEM, 0) >= 8 and NOVA not in cores


def test_a_lista_de_alunos_em_excel_segue_a_cor(escolas):
    (cliente, escola), _ = escolas
    _escolher(cliente, lista=VERMELHO_ESCURO)
    escola.refresh_from_db()
    cores, _ = _fundos(lista.lista_xlsx(escola, 'Lista', []))
    assert cores.get(NOVA, 0) >= 1 and ORIGEM not in cores


def test_a_folha_de_resposta_em_excel_segue_a_cor(escolas):
    (cliente, escola), _ = escolas

    def gerar():
        esc = fr.montar_dados_escola(escola)
        cfg = fr.normalizar_config({'disciplina': 'Matemática', 'n_perguntas': 20, 'n_alternativas': 4}, esc)
        return fr.gerar_folhas_xlsx(esc, [None], cfg)[0]

    assert _fundos(gerar())[0].get(ORIGEM, 0) >= 1
    _escolher(cliente, folha_resposta=VERMELHO_ESCURO)
    escola.refresh_from_db()
    cores, _ = _fundos(gerar())
    assert cores.get(NOVA, 0) >= 1 and ORIGEM not in cores


def test_cada_escola_so_ve_a_sua_cor_no_excel(escolas):
    (cliente_a, a), (_, b) = escolas
    _escolher(cliente_a, lista=VERMELHO_ESCURO)
    a.refresh_from_db()
    b.refresh_from_db()
    assert NOVA in _fundos(_calendario(a))[0]
    assert NOVA not in _fundos(_calendario(b))[0]


def test_ficheiro_fora_de_um_documento_da_escola_nao_muda(escolas):
    from apps.documentos.services.xlsx_seguro import guardar_xlsx_seguro
    wb = openpyxl.Workbook()
    ws = wb.active
    for i in range(3):
        c = ws.cell(row=1, column=i + 1, value=f'C{i}')
        c.fill = openpyxl.styles.PatternFill('solid', start_color=ORIGEM)
    cores, _ = _fundos(guardar_xlsx_seguro(wb))
    assert cores.get(ORIGEM) == 3
