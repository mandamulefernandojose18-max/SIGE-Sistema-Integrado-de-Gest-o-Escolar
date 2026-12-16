"""Termos de Exame: quem emite, quem tem direito, numeração estável, PDF e isolamento entre escolas."""
import io

import pytest
from pypdf import PdfReader
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.documentos.services.pdf_service import gerar_certificado_pdf, gerar_declaracao_pdf
from apps.notas.models import NotaExame, TermoExame
from apps.tenants.models import Escola
from apps.turmas.models import Turma

URL = '/api/v1/notas/termos-exame/'
PDF = '/api/v1/notas/termos-exame/pdf/'


@pytest.fixture
def cenario(db):
    a = Escola.objects.create(nome='Escola A Teste', nif_cnpj='NUIT_TE_A', email='a.te@sige.mz', status='ATIVA',
                              distrito='Massinga', provincia='Inhambane', ano_letivo_ativo='2026',
                              director_nome='Director Teste Um')
    b = Escola.objects.create(nome='Escola B Teste', nif_cnpj='NUIT_TE_B', email='b.te@sige.mz', status='ATIVA')

    def conta(role, escola, email):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=f'Conta {role}',
                                        escola=escola)
        c = APIClient()
        c.force_authenticate(u)
        return c

    turma = Turma.objects.create(escola=a, nome='10A', grau_ano='10ª Classe', ano_letivo='2026')
    mat = Disciplina.objects.create(escola=a, nome='Matemática', codigo='MAT', classe='10ª Classe', area='Geral',
                                    tem_exame=True)

    def aluno(nome, genero, matricula, freq, exame):
        al = Aluno.objects.create(escola=a, turma=turma, matricula=matricula, nome=nome, genero=genero,
                                  data_nascimento='2010-03-04', pai='Pai Teste', mae='Mae Teste')
        NotaExame.objects.create(escola=a, aluno=al, disciplina=mat, turma=turma, ano_letivo='2026',
                                 nota_frequencia=freq, exame_1epoca=exame)
        return al

    return {
        'a': a, 'b': b, 'turma': turma,
        'aprovado': aluno('Alberto Teste', 'M', 'TE-1', 14, 12),
        'pendente': aluno('Berta Teste', 'F', 'TE-2', 13, None),
        'excluido': aluno('Carlos Teste', 'M', 'TE-3', 6, None),
        'secr': conta('SECRETARIA', a, 'secr.te@sige.mz'),
        'dap': conta('DAP', a, 'dap.te@sige.mz'),
        'prof': conta('PROFESSOR', a, 'prof.te@sige.mz'),
        'fin': conta('FINANCEIRO', a, 'fin.te@sige.mz'),
        'outra': conta('CHEFE_SECRETARIA', b, 'outra.te@sige.mz'),
    }


def _texto(resposta):
    leitor = PdfReader(io.BytesIO(resposta.content))
    return len(leitor.pages), ' '.join(' '.join(p.extract_text().split()) for p in leitor.pages)


def _pdf(cliente, turma, extra=''):
    return cliente.get(f'{PDF}?turma={turma.id}&anoLetivo=2026&carimbo=nao{extra}')


@pytest.mark.django_db
class TestTermosExame:
    def test_perfis_e_isolamento(self, cenario):
        for quem in ('prof', 'fin'):
            assert cenario[quem].get(URL).status_code == 403
            assert _pdf(cenario[quem], cenario['turma']).status_code == 403
        for quem in ('secr', 'dap'):
            r = cenario[quem].get(f'{URL}?ano=2026')
            assert [t['nome'] for t in r.data['data']['turmas']] == ['10A']
        assert cenario['outra'].get(f'{URL}?ano=2026').data['data']['turmas'] == []
        assert cenario['outra'].get(f'{URL}?ano=2026&turma={cenario["turma"].id}').status_code == 404
        assert _pdf(cenario['outra'], cenario['turma']).status_code == 404

    def test_candidatos_e_numeracao_estavel(self, cenario):
        d = cenario['secr'].get(f'{URL}?ano=2026&turma={cenario["turma"].id}').data['data']
        assert [c['nome'] for c in d['candidatos']] == ['Alberto Teste', 'Berta Teste']
        assert d['sem_direito'] == 1 and all(c['numero'] is None for c in d['candidatos'])
        assert not TermoExame.objects.exists()                  # listar não gasta números

        # só o segundo: fica com o n.º 1; depois a turma inteira mantém-no e dá o 2 ao primeiro
        r = _pdf(cenario['secr'], cenario['turma'], f'&aluno={cenario["pendente"].id}')
        assert r.status_code == 200, r.content[:300]
        assert _texto(r)[0] == 1
        r = _pdf(cenario['dap'], cenario['turma'])
        paginas, _ = _texto(r)
        assert r.status_code == 200 and paginas == 2
        numeros = dict(TermoExame.objects.values_list('aluno_id', 'numero'))
        assert numeros == {cenario['pendente'].id: 1, cenario['aprovado'].id: 2}
        assert _pdf(cenario['secr'], cenario['turma']).status_code == 200
        assert TermoExame.objects.count() == 2

    def test_conteudo_do_termo(self, cenario):
        _, texto = _texto(_pdf(cenario['secr'], cenario['turma'], f'&aluno={cenario["aprovado"].id}'))
        for esperado in ('TERMO DE EXAME N.º 001/2026', 'Alberto Teste', 'Pai Teste', 'Matemática',
                         'treze valores', 'Aprovado', 'Director Teste Um', 'Chefe da Secretaria'):
            assert esperado in texto, esperado
        _, texto = _texto(_pdf(cenario['secr'], cenario['turma'], f'&aluno={cenario["pendente"].id}'))
        assert 'Aprovad' not in texto and 'Reprovad' not in texto     # sem exame lançado não há resultado

    def test_declaracao_e_certificado_usam_o_numero_real(self, cenario):
        al = cenario['aprovado']
        url = f'/api/v1/impressao/declaracao/{al.id}/'

        def pdfs():
            disciplinas = [{'nome': 'Matemática', 'media_anual': 13}]
            decl = gerar_declaracao_pdf(al, cenario['a'], '2026', disciplinas, media_global=13)
            cert = gerar_certificado_pdf(al, cenario['a'], '2026', disciplinas, media_global=13,
                                         codigo_autenticidade='CERT-TESTE')
            return [_texto(type('R', (), {'content': p}))[1] for p in (decl, cert)]

        # sem termo emitido: espaço para preencher à mão, nunca um número inventado, e nada é numerado
        r = cenario['secr'].get(url)
        assert r.status_code == 200, r.content[:300]
        assert (r.data['termoExames'], r.data['folha'], r.data['temExame']) == ('', '', True)
        decl, cert = pdfs()
        assert 'sob o número ______' in decl and '124' not in decl
        assert 'Termo de Exames nº ______' in cert
        assert not TermoExame.objects.exists()

        # depois de emitido o Termo, os dois documentos levam esse número
        TermoExame.objects.create(escola=cenario['a'], aluno=al, turma=cenario['turma'], ano_letivo='2026',
                                  numero=7, aluno_nome=al.nome)
        r = cenario['secr'].get(url)
        assert (r.data['termoExames'], r.data['folha']) == ('7', '7')
        lote = cenario['secr'].get(f'/api/v1/impressao/lote/turma/{cenario["turma"].id}/?tipo=DECLARACAO')
        assert lote.status_code == 200, lote.content[:300]
        assert '7' in [d.get('termoExames') for d in lote.data['documentos']]
        decl, cert = pdfs()
        assert 'sob o número 7, folha 7' in decl
        assert 'Termo de Exames nº 7' in cert

        # classe sem exame: a declaração não remete para o Livro de Termos
        setima = Turma.objects.create(escola=cenario['a'], nome='7A', grau_ano='7ª Classe', ano_letivo='2026')
        al.turma = setima
        al.save(update_fields=['turma'])
        TermoExame.objects.all().delete()
        assert cenario['secr'].get(url).data['temExame'] is False
        decl = _texto(type('R', (), {'content': gerar_declaracao_pdf(al, cenario['a'], '2026', [])}))[1]
        assert 'livro do termo' not in decl and 'No ano lectivo de 2026' in decl

    def test_excluido_e_carimbo(self, cenario):
        assert _pdf(cenario['secr'], cenario['turma'], f'&aluno={cenario["excluido"].id}').status_code == 400
        r = cenario['secr'].get(f'{PDF}?turma={cenario["turma"].id}&anoLetivo=2026')
        assert r.status_code == 409 and not TermoExame.objects.exists()
        r = cenario['secr'].get(f'{PDF}?turma={cenario["turma"].id}&anoLetivo=2026&carimbo=sim')
        assert r.status_code == 200 and _texto(r)[0] == 2
