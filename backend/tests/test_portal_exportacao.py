"""Portal do aluno: exportação só em PDF e só com autorização da Direcção Pedagógica; média só com todas as notas."""
import pytest
from rest_framework.test import APIClient

from apps.alunos.exportacao_portal import estado_exportacao, pdf_autorizado




class _Escola:
    def __init__(self, sim, docs):
        self.portal_exportacao_pdf = sim
        self.portal_exportacao_documentos = docs


def test_por_omissao_nada_e_exportavel():
    assert estado_exportacao(_Escola(False, [])) == (False, [])
    assert not pdf_autorizado(_Escola(False, ['BOLETIM']), 'BOLETIM')


def test_so_os_documentos_marcados_e_validos():
    e = _Escola(True, ['BOLETIM', 'INVENTADO'])
    assert estado_exportacao(e) == (True, ['BOLETIM'])
    assert pdf_autorizado(e, 'BOLETIM') and not pdf_autorizado(e, 'FALTAS')

