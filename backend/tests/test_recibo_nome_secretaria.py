"""O recibo leva, por baixo do traço da Secretaria, o nome registado do Chefe da Secretaria."""
import io

import docx

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.documentos.services.docx_service import gerar_recibo_docx
from apps.documentos.services.pdf_service import duplicar_na_mesma_folha, gerar_recibo_meia_folha_pdf, gerar_recibo_pdf
from apps.pagamentos.models import Pagamento
from apps.tenants.models import Escola, Plano

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

NOME = 'Nome da Chefe de Teste'


def _pagamento():
    plano = Plano.objects.create(nome='PLANO_RECIBO_NOME', preco=1, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='500000003', email='s@sige.mz', status='ATIVA', plano=plano)
    aluno = Aluno.objects.create(escola=escola, matricula='S-1', nome='Aluno', apelido='Teste',
                                 data_nascimento='2010-01-01', genero='M')
    pag = Pagamento.objects.create(escola=escola, aluno=aluno, descricao='Propina', mes_referencia='2026-03', valor=100,
                                   valor_pago=100, status='PAGO', metodo_pagamento='NUMERARIO', data_vencimento='2026-03-10')
    return escola, pag


def _paginas(conteudo):
    pdf = fitz.open(stream=conteudo, filetype='pdf')
    assert len(pdf) == 1
    pagina = pdf[0]
    letras = sorted({(s['text'].strip(), round(s['size'], 1)) for b in pagina.get_text('dict')['blocks']
                     for l in b.get('lines', []) for s in l['spans'] if 'RECIBO DE PAGAMENTO' in s['text']})
    return pagina, letras


def test_nome_por_baixo_do_traco_nas_duas_vias_sem_encolher_o_recibo(db):
    escola, pag = _pagamento()
    geradores = (lambda: gerar_recibo_pdf(pag, escola), lambda: duplicar_na_mesma_folha(gerar_recibo_meia_folha_pdf(pag, escola)),
                 lambda: duplicar_na_mesma_folha(gerar_recibo_meia_folha_pdf(pag, escola, com_carimbo=True)))
    antes = [_paginas(g())[1] for g in geradores]
    assert all(NOME not in _paginas(g())[0].get_text() for g in geradores)   # sem registo não sai nome nenhum
    Usuario.objects.create_user(email='chefe.s@sige.mz', password='password123', role='CHEFE_SECRETARIA', escola=escola, nome=NOME)
    for vias, gerar, letra in zip((1, 2, 2), geradores, antes):
        pagina, depois = _paginas(gerar())
        assert depois == letra
        nomes = pagina.search_for(NOME)
        assert len(nomes) == vias
        tracos = pagina.search_for('__________________________________')
        for r in nomes:
            assert any(t.y0 < r.y0 < t.y1 + 20 and t.x0 - 20 <= r.x0 and r.x1 <= t.x1 + 20 for t in tracos)
    palavra = docx.Document(io.BytesIO(gerar_recibo_docx(pag, escola)))
    assert any(f'______\n{NOME}\nAssinatura' in p.text for p in palavra.paragraphs)
