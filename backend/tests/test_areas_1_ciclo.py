"""Classe de exame do 1.º Ciclo (7.ª–9.ª): o não repetente faz CCS, MCN e AP; o repetente escolhe por área."""
import io

import docx
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.inscricao import cursa
from apps.alunos.models import Aluno
from apps.disciplinas.models import AreaSeccao, AreaSeccaoDisciplina, Disciplina
from apps.documentos.services.docx_service import gerar_recibo_docx
from apps.pagamentos.models import Pagamento
from apps.tenants.models import Escola

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

NOMES = (('Língua Portuguesa', 'LP-9'), ('História', 'HIS-9'), ('Matemática', 'MAT-9'), ('Biologia', 'BIO-9'),
         ('Educação Física', 'EF-9'))


@pytest.fixture
def cenario(db):
    escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='500000009', email='areas@sige.mz', status='ATIVA',
                                   ano_letivo_ativo='2026', config_classes_exames={'8ª Classe': False, '9ª Classe': True})
    for nome in ('CCS', 'MCN'):   # mesmo com áreas no plano, a matrícula não obriga a escolher uma
        AreaSeccao.objects.create(escola=escola, classe='9ª Classe', nome=nome)
    discs = {n: Disciplina.objects.create(escola=escola, nome=n, codigo=c, classe='9ª Classe') for n, c in NOMES}
    u = Usuario.objects.create_user(email='secr.areas@sige.mz', password='password123', role='SECRETARIA', escola=escola, nome='Sec')
    api = APIClient()
    api.force_authenticate(u)
    return escola, discs, api


def _matricular(api, **extra):
    corpo = {'nome': 'Novo', 'apelido': 'Aluno', 'data_nascimento': '2011-02-02', 'genero': 'F', 'classe': '9ª Classe',
             'area': 'Ensino Geral', **extra}
    r = api.post('/api/v1/alunos/', corpo, format='json')
    assert r.status_code == 201, r.data
    return Aluno.objects.get(id=r.data['data']['id'])


def _texto(pdf):
    doc = fitz.open(stream=pdf, filetype='pdf')
    assert len(doc) == 1
    return ' '.join(doc[0].get_text().split())


def _boletim(api, aluno):
    r = api.get(f'/api/v1/impressao/matricula/{aluno.id}/pdf?carimbo=nao')
    assert r.status_code == 200
    return _texto(r.content)


def test_nao_repetente_faz_todas_as_areas(cenario):
    escola, discs, api = cenario
    r = api.get('/api/v1/alunos/disciplinas-inscricao/?classe=9ª Classe&area=MCN')
    assert [a['sigla'] for a in r.data['areas']] == ['CCS', 'MCN', 'AP']
    assert {d['nome']: d['area_exame'] for d in r.data['data']} == {
        'Língua Portuguesa': 'CCS', 'História': 'CCS', 'Matemática': 'MCN', 'Biologia': 'MCN', 'Educação Física': 'AP'}
    aluno = _matricular(api)
    assert all(cursa(aluno, d) for d in discs.values())
    texto = _boletim(api, aluno)
    assert 'CCS, MCN, AP' in texto and 'CCS — Ciências Sociais e Comunicação' in texto and 'AP — Artes' in texto
    assert all(n in texto for n, _ in NOMES)


def test_repetente_so_as_areas_que_escolheu(cenario):
    escola, discs, api = cenario
    aluno = _matricular(api, repetente=True, disciplinas_inscritas=[str(discs['Matemática'].id), str(discs['Biologia'].id)])
    assert cursa(aluno, discs['Biologia']) and not cursa(aluno, discs['História'])
    texto = _boletim(api, aluno)
    assert 'REPETENTE' in texto and 'MCN — ' in texto and 'CCS' not in texto and 'História' not in texto


@pytest.mark.parametrize('duplicado', ['', '&duplicado=1'])
def test_recibo_de_matricula_traz_as_disciplinas_por_area(cenario, duplicado):
    escola, discs, api = cenario
    aluno = _matricular(api)
    base = dict(escola=escola, aluno=aluno, valor=100, valor_pago=100, status='PAGO', metodo_pagamento='NUMERARIO',
                data_vencimento='2026-03-10')
    matricula = Pagamento.objects.create(descricao='Matrícula', mes_referencia='MATRIC-2026', **base)
    mensal = Pagamento.objects.create(descricao='Propina', mes_referencia='2026-03', **base)
    url = lambda p: f'/api/v1/impressao/recibo/{p.id}/pdf?carimbo=nao{duplicado}'
    vias = 2 if duplicado else 1
    texto = _texto(api.get(url(matricula)).content)
    assert texto.count('Disciplinas (CCS):') == vias and texto.count('Disciplinas (AP):') == vias and 'CCS, MCN, AP' in texto
    texto = _texto(api.get(url(mensal)).content)
    assert 'Disciplinas (' not in texto and 'CCS, MCN, AP' in texto
    dados = api.get(f'/api/v1/impressao/recibo/{matricula.id}').data['data']
    assert dados['areas'] == 'CCS, MCN, AP' and [g['area'] for g in dados['disciplinas_por_area']] == ['CCS', 'MCN', 'AP']
    palavra = docx.Document(io.BytesIO(gerar_recibo_docx(matricula, escola)))
    assert any('Disciplinas (MCN):' in c.text for t in palavra.tables for linha in t.rows for c in linha.cells)


def test_classe_sem_exame_fica_como_estava(cenario):
    escola, discs, api = cenario
    Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT-8', classe='8ª Classe')
    r = api.get('/api/v1/alunos/disciplinas-inscricao/?classe=8ª Classe')
    assert r.data['areas'] == [] and r.data['data'][0]['area_exame'] is None
    texto = _boletim(api, _matricular(api, classe='8ª Classe'))
    assert 'CCS' not in texto


@pytest.mark.parametrize('classe', ['10ª Classe', '11ª Classe', '12ª Classe'])
def test_2_ciclo_continua_a_escolher_a_area(cenario, classe):
    escola, discs, api = cenario
    escola.config_classes_exames = {**escola.config_classes_exames, classe: True}
    escola.save()
    for area, nome in (('Ciências com Biologia', 'Biologia'), ('Letras com História', 'História')):
        seccao = AreaSeccao.objects.create(escola=escola, classe=classe, nome=area)
        d = Disciplina.objects.create(escola=escola, nome=nome, codigo=f'{nome[:3]}-{classe[:2]}', classe=classe)
        AreaSeccaoDisciplina.objects.create(escola=escola, area=seccao, disciplina=d)
    r = api.get(f'/api/v1/alunos/disciplinas-inscricao/?classe={classe}&area=Ciências com Biologia')
    assert r.data['areas'] == [] and [d['nome'] for d in r.data['data']] == ['Biologia']
    corpo = {'nome': 'Sem', 'apelido': 'Area', 'data_nascimento': '2009-02-02', 'genero': 'M', 'classe': classe}
    assert api.post('/api/v1/alunos/', corpo, format='json').status_code == 400   # a área continua obrigatória
    aluno = _matricular(api, classe=classe, area='Ciências com Biologia')
    texto = _boletim(api, aluno)
    assert 'Ciências com Biologia' in texto and 'CCS' not in texto and 'MCN' not in texto
    pag = Pagamento.objects.create(escola=escola, aluno=aluno, descricao='Matrícula', mes_referencia='MATRIC-2026', valor=100,
                                   valor_pago=100, status='PAGO', metodo_pagamento='NUMERARIO', data_vencimento='2026-03-10')
    recibo = _texto(api.get(f'/api/v1/impressao/recibo/{pag.id}/pdf?carimbo=nao').content)
    assert 'Disciplinas (' not in recibo and 'Ciências com Biologia' in recibo


def test_todos_os_guias_do_assistente_tem_texto_e_destino():
    from apps.assistente import guias, guias_seguranca
    for g in guias.GUIAS + guias_seguranca.GUIAS_SEGURANCA:
        assert g.get('texto') and g.get('chaves'), g['id']

