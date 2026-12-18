"""O Boletim de Matrícula termina, depois das assinaturas, com a data e a hora em que foi processado."""
import re

from apps.alunos.models import Aluno
from apps.documentos.services.pdf_service import gerar_matricula_pdf
from apps.tenants.models import Escola, Plano

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz


def test_rodape_processado_por_computador_e_a_ultima_coisa(db):
    plano = Plano.objects.create(nome='PLANO_RODAPE', preco=1, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='500000001', email='r@sige.mz', status='ATIVA', plano=plano)
    aluno = Aluno.objects.create(escola=escola, matricula='R-1', nome='Aluno', apelido='Teste',
                                 data_nascimento='2010-01-01', genero='M')
    pdf = fitz.open(stream=gerar_matricula_pdf(aluno, escola), filetype='pdf')
    assert len(pdf) == 1
    texto = ' '.join(pdf[0].get_text().split())
    assert re.search(r'Processado por Computador aos \d{2}/\d{2}/\d{4} às \d{2}:\d{2}:\d{2} • Autenticação Digital SIGE', texto)
    rodape = pdf[0].search_for('Processado por Computador')[0]
    assinaturas = [r for alvo in ('O Aluno', 'A Secretaria Escolar', 'O Director da Escola', '_______') for r in pdf[0].search_for(alvo)]
    assert rodape.y0 >= max(r.y1 for r in assinaturas) - 1
