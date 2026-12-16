"""Declarações e certificados: só nomes, categorias e números registados; sem registo, espaço em branco."""
import io

import pytest
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.documentos.services.docx_service import gerar_certificado_docx, gerar_declaracao_docx
from apps.documentos.services.excel_service import gerar_declaracao_xlsx
from apps.documentos.services.pdf_service import gerar_certificado_pdf, gerar_declaracao_pdf
from apps.documentos.views import montar_payload_certificado, montar_payload_declaracao
from apps.tenants.models import Escola
from apps.turmas.models import Turma

INVENTADOS = ('Pero Chitofo', 'Zunguze', 'Técnica Profissional', 'Especialista de Educação', 'pauta nº 01')
DISCIPLINAS = [{'nome': 'Matemática', 'codigo': 'MAT', 'media_anual': 13, 't1': 13, 't2': 13, 't3': 13,
                'situacao': 'Aprovado'}]


@pytest.fixture
def aluno(db):
    escola = Escola.objects.create(nome='Escola Teste Assinaturas', nif_cnpj='NUIT_ASS', email='ass@sige.mz',
                                   status='ATIVA', distrito='Massinga', provincia='Inhambane', ano_letivo_ativo='2026')
    turma = Turma.objects.create(escola=escola, nome='10A', grau_ano='10ª Classe', ano_letivo='2026')
    return Aluno.objects.create(escola=escola, turma=turma, matricula='AS-1', nome='Aluno Teste', genero='M',
                                data_nascimento='2010-03-04')


def _pdf(conteudo):
    return ' '.join(' '.join(p.extract_text().split()) for p in PdfReader(io.BytesIO(conteudo)).pages)


def _documentos(al):
    """Texto dos quatro ficheiros onde aparecem assinaturas."""
    args = (al, al.escola, '2026', DISCIPLINAS)
    docx = Document(io.BytesIO(gerar_declaracao_docx(*args, media_global=13)))
    livro = load_workbook(io.BytesIO(gerar_declaracao_xlsx(*args, media_global=13)))
    return {
        'declaracao': _pdf(gerar_declaracao_pdf(*args, media_global=13)),
        'certificado': _pdf(gerar_certificado_pdf(*args, media_global=13, codigo_autenticidade='CERT-TESTE')),
        'word': ' '.join(p.text for p in docx.paragraphs),
        'excel': ' '.join(str(c) for f in livro for linha in f.iter_rows(values_only=True) for c in linha if c),
    }


def _payloads(al):
    avaliacao = {'resultado': 'Aprovado'}
    return (montar_payload_declaracao(al, al.escola, DISCIPLINAS, 13, avaliacao),
            montar_payload_certificado(al, al.escola, DISCIPLINAS, 13, avaliacao))


@pytest.mark.django_db
def test_sem_registo_fica_em_branco(aluno):
    decl, cert = _payloads(aluno)
    assert (decl['directorNome'], decl['directorCarreira']) == ('', '')
    assert (cert['chefeSecretariaNome'], cert['chefeSecretariaCarreira']) == ('', '')

    textos = _documentos(aluno)
    for nome, texto in textos.items():
        for inventado in INVENTADOS:
            assert inventado not in texto, f'{inventado} em {nome}'
    assert 'pauta nº ______' in textos['certificado']
    assert '______, Chefe da secretaria' in textos['certificado']


@pytest.mark.django_db
def test_usa_os_nomes_e_categorias_das_contas(aluno):
    for role, nome, categoria in (('DIRECTOR_ESCOLA', 'Directora Registada', 'DN1'),
                                  ('CHEFE_SECRETARIA', 'Chefe Registado', 'Tecnico Superior')):
        u = Usuario.objects.create_user(email=f'{role.lower()}@sige.mz', password='SchoolPass2026!', role=role,
                                        nome=nome, escola=aluno.escola)
        u.categoria = categoria
        u.save(update_fields=['categoria'])

    decl, cert = _payloads(aluno)
    assert (decl['directorNome'], decl['directorCarreira']) == ('Directora Registada', 'DN1')
    assert (cert['chefeSecretariaNome'], cert['chefeSecretariaCarreira']) == ('Chefe Registado', 'Tecnico Superior')

    textos = _documentos(aluno)
    for esperado in ('Directora Registada', '/DN1/', 'Chefe Registado', '/Tecnico Superior/'):
        assert esperado in textos['certificado'], esperado
    assert 'Directora Registada' in textos['declaracao'] and '/DN1/' in textos['declaracao']

@pytest.mark.django_db
def test_naturalidade_nao_registada_fica_em_branco(aluno):
    """A naturalidade nunca é a da escola nem um valor por omissão."""
    def certificados():
        args = (aluno, aluno.escola, '2026', DISCIPLINAS)
        docx = Document(io.BytesIO(gerar_certificado_docx(*args, media_global=13, codigo_autenticidade='CERT-TESTE')))
        return (_pdf(gerar_certificado_pdf(*args, media_global=13, codigo_autenticidade='CERT-TESTE')),
                ' '.join(p.text for p in docx.paragraphs))

    assert (aluno.distrito, aluno.provincia) == ('', '')
    decl, cert = _payloads(aluno)
    assert [(d['aluno']['distrito'], d['aluno']['provincia']) for d in (decl, cert)] == [('', ''), ('', '')]
    pdf, word = certificados()
    assert 'natural de ______, distrito de ______, província de ______' in pdf
    assert 'natural de ______, província de ______' in word

    aluno.distrito, aluno.provincia = 'Vilankulo', 'Inhambane'
    aluno.save()
    assert _payloads(aluno)[1]['aluno']['distrito'] == 'Vilankulo'
    pdf, word = certificados()
    assert 'natural de Vilankulo, distrito de Vilankulo, província de Inhambane' in pdf
    assert 'natural de Vilankulo, província de Inhambane' in word
