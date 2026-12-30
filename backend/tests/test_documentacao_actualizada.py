"""A documentação tem de acompanhar o sistema (skill `material-portais`). Se falhar, o deploy não avança.

Corrigir com:  backend\\venv\\Scripts\\python.exe docs\\manuais\\actualizar_documentacao.py
"""
import json
import re
import sys
from pathlib import Path

from docx import Document

MANUAIS = Path(__file__).resolve().parents[2] / 'docs' / 'manuais'
sys.path.insert(0, str(MANUAIS))

import manifesto  # noqa: E402
from conteudo_portais import DESCRICOES  # noqa: E402

COMANDO = r'Corra: backend\venv\Scripts\python.exe docs\manuais\actualizar_documentacao.py'


def test_a_documentacao_descreve_a_versao_actual():
    versao = manifesto.versao()
    texto = manifesto.DOC.read_text(encoding='utf-8')
    assert re.search(rf'Versão do Sistema:[*\s`]*{re.escape(versao)}', texto), \
        f'Actualize «Versão do Sistema» para {versao} em {manifesto.DOC.name}.'
    assert re.search(rf'^##.*v{re.escape(versao)}', texto, re.M), \
        f'Falta em {manifesto.DOC.name} uma secção «## ... (v{versao})» a descrever o que mudou.'


def test_cada_pagina_de_cada_portal_tem_descricao():
    faltam = sorted({i for lista in manifesto.menus().values() for i, _ in lista} - set(DESCRICOES))
    assert not faltam, f'Sem descrição em docs/manuais/conteudo_portais.py: {faltam}'


def test_pdf_e_word_foram_gerados_depois_da_ultima_alteracao():
    gravado = json.loads(manifesto.MANIFESTO.read_text(encoding='utf-8'))
    mudou = [c for c, valor in manifesto.estado().items() if gravado.get(c) != valor]
    assert not mudou, f'Material desactualizado (mudou: {", ".join(mudou)}). {COMANDO}'


def test_word_sem_enderecos_ip():
    d = Document(str(manifesto.RAIZ / 'backend' / 'material_portais' / 'documentacao' / 'Documentacao_SIGEIMA.docx'))
    texto = '\n'.join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])
    assert not re.findall(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])', texto)
