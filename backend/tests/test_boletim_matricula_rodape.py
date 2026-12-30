"""O Boletim de Matrícula termina, depois das assinaturas, com a data e a hora em que foi processado."""
import re

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.documentos.services.pdf_service import gerar_matricula_pdf
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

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
    assert re.search(r'Processado por Computador aos \d{2}/\d{2}/\d{4} às \d{2}:\d{2}:\d{2} • Autenticação Digital SIGEIMA', texto)
    rodape = pdf[0].search_for('Processado por Computador')[0]
    assinaturas = [r for alvo in ('O Aluno', 'Chefe da Secretaria', 'O Director da Escola', '_______') for r in pdf[0].search_for(alvo)]
    assert rodape.y0 >= max(r.y1 for r in assinaturas) - 1


def test_nomes_do_chefe_da_secretaria_e_do_director_por_baixo_do_traco(db):
    plano = Plano.objects.create(nome='PLANO_NOMES', preco=1, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='500000002', email='n@sige.mz', status='ATIVA', plano=plano,
                                   director_nome='Nome do Director de Teste')
    Usuario.objects.create_user(email='chefe@sige.mz', password='password123', role='CHEFE_SECRETARIA', escola=escola,
                                nome='Nome da Chefe de Teste')
    turma = Turma.objects.create(escola=escola, nome='10A', grau_ano='10ª', ano_letivo='2026')
    aluno = Aluno.objects.create(escola=escola, turma=turma, classe='10ª', matricula='N-1', nome='Aluno', apelido='Teste',
                                 data_nascimento='2010-01-01', genero='M')
    pdf = fitz.open(stream=gerar_matricula_pdf(aluno, escola), filetype='pdf')
    assert len(pdf) == 1
    pagina = pdf[0]
    letras = {s['text'].strip(): round(s['size'], 1) for b in pagina.get_text('dict')['blocks']
              for l in b.get('lines', []) for s in l['spans']}
    assert letras['Nome completo'] == 10.0 and letras['REPÚBLICA DE MOÇAMBIQUE'] == 8.0   # a folha não encolheu
    tracos = sorted(pagina.search_for('_______________________'), key=lambda r: r.x0)
    _, traco_chefe, traco_director = [r for r in tracos if r.y0 > pagina.search_for('O Chefe da Secretaria')[0].y0]
    for nome, traco in (('Nome da Chefe de Teste', traco_chefe), ('Nome do Director de Teste', traco_director)):
        [r] = pagina.search_for(nome)
        assert r.y0 >= traco.y0 and traco.x0 - 20 <= r.x0 and r.x1 <= traco.x1 + 20
        assert pagina.search_for('Processado por Computador')[0].y0 >= r.y1 - 1
    assert 'Aluno Teste' not in pagina.get_text(clip=(0, tracos[-1].y0 - 5, pagina.rect.width, pagina.rect.height))


def test_titulo_e_chefe_da_secretaria_conforme_o_genero_registado(db):
    plano = Plano.objects.create(nome='PLANO_TITULO', preco=1, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='500000004', email='t@sige.mz', status='ATIVA', plano=plano)
    aluno = Aluno.objects.create(escola=escola, matricula='T-1', nome='Aluno', apelido='Teste',
                                 data_nascimento='2010-01-01', genero='M')
    texto = lambda: ' '.join(fitz.open(stream=gerar_matricula_pdf(aluno, escola), filetype='pdf')[0].get_text().split())
    assert 'O Chefe da Secretaria' in texto() and 'A Secretaria Escolar' not in texto()
    Usuario.objects.create_user(email='chefa@sige.mz', password='password123', role='CHEFE_SECRETARIA', escola=escola,
                                nome='Nome da Chefe de Teste', genero='F')
    assert 'A Chefe da Secretaria' in texto()


def test_cabecalho_leva_nuit_telefone_email_e_localizacao_da_escola(db):
    plano = Plano.objects.create(nome='PLANO_CONTACTOS', preco=1, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='500000005', email='c@sige.mz', status='ATIVA', plano=plano,
                                   telefone='840000000', distrito='Massinga', provincia='Inhambane')
    aluno = Aluno.objects.create(escola=escola, matricula='C-1', nome='Aluno', apelido='Teste',
                                 data_nascimento='2010-01-01', genero='M')
    pdf = fitz.open(stream=gerar_matricula_pdf(aluno, escola), filetype='pdf')
    assert len(pdf) == 1
    texto = ' '.join(pdf[0].get_text().split())
    assert 'NUIT: 500000005 • Tel: 840000000 • Email: c@sige.mz • Localização: Massinga, Inhambane' in texto
    assert pdf[0].search_for('NUIT: 500000005')[0].y1 <= pdf[0].search_for('BOLETIM DE MATRÍCULA')[0].y0 + 1
    letras = {s['text'].strip(): round(s['size'], 1) for b in pdf[0].get_text('dict')['blocks']
              for l in b.get('lines', []) for s in l['spans']}
    assert letras['Nome completo'] == 10.0   # a folha não encolheu
