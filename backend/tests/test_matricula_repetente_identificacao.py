"""Matrícula de repetente (disciplinas), documentos de identificação e fotografia meio corpo."""
import io
import zipfile

import pymupdf
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.inscricao import cursa
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.notas.models import Nota
from apps.professores.models import Professor
from apps.tenants.models import Escola
from apps.turmas.models import Turma
from common.utils import foto_meio_corpo

URL_ALUNOS = '/api/v1/alunos/'
URL_DOCS = '/api/v1/documentos-identificacao/'
PDF = b'%PDF-1.4\n%teste\n'


@pytest.fixture
def cenario(db, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    escola = Escola.objects.create(nome='Escola Repetentes', nif_cnpj='NUIT_REP', email='rep@sige.mz', status='ATIVA',
                                   ano_letivo_ativo='2026', config_classes_exames={'8ª Classe': False})

    def cliente(role, email, **extra):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=role, escola=escola, **extra)
        c = APIClient()
        c.force_authenticate(u)
        return c

    discs = {n: Disciplina.objects.create(escola=escola, nome=n, codigo=c, classe='8ª Classe')
             for n, c in (('Matemática', 'MAT-8'), ('Português', 'LP-8'), ('História', 'HIS-8'))}
    return {'escola': escola, 'discs': discs, 'cliente': cliente,
            'secretaria': cliente('SECRETARIA', 'secr.rep@sige.mz')}


def _aluno(cenario, **extra):
    dados = {'escola': cenario['escola'], 'nome': 'Aluno', 'apelido': 'Real', 'data_nascimento': '2012-01-01',
             'genero': 'M', 'classe': '8ª Classe', **extra}
    return Aluno.objects.create(**dados)


def _matricular(cenario, **extra):
    corpo = {'nome': 'Novo', 'apelido': 'Aluno', 'data_nascimento': '2012-02-02', 'genero': 'F',
             'classe': '8ª Classe', **extra}
    return cenario['secretaria'].post(URL_ALUNOS, corpo, format='json')


@pytest.mark.django_db
class TestPercursoAnterior:
    def test_ultima_escola_e_documentos_entregues_gravam_e_saem_no_boletim(self, cenario):
        r = _matricular(cenario, ultima_escola='Escola Primária Anterior', ultima_escola_ano='2025',
                        documentos_processo=[c for c, _ in Aluno.DOCUMENTOS_PROCESSO])
        assert r.status_code == 201, r.data
        a = Aluno.objects.get(id=r.data['data']['id'])
        assert (a.ultima_escola_ano, a.documentos_processo) == ('2025', [c for c, _ in Aluno.DOCUMENTOS_PROCESSO])
        pdf = cenario['secretaria'].get(f'/api/v1/impressao/matricula/{a.id}/pdf?carimbo=nao')
        assert pdf.status_code == 200
        with pymupdf.open(stream=pdf.content, filetype='pdf') as d:
            assert d.page_count == 1
            texto = d[0].get_text()
            letras = {s['text'].strip(): round(s['size'], 1)
                      for b in d[0].get_text('dict')['blocks'] for l in b.get('lines', []) for s in l['spans']}
        assert 'Escola Primária Anterior' in texto and '2025' in texto
        assert 'Documentação do Processo Individual entregue:' in texto
        assert 'Sim: BI, Passaporte, DIRE' in texto
        # só o cabeçalho é pequeno; o corpo mantém-se a 10 pt (a página não foi encolhida)
        assert letras['REPÚBLICA DE MOÇAMBIQUE'] == 8.0 and letras['Nome completo'] == 10.0
        assert letras[a.escola.nome.upper()] == 11.5      # o nome da escola sai maior

        r = cenario['secretaria'].patch(f'{URL_ALUNOS}{a.id}/', {'documentos_processo': []}, format='json')
        assert r.status_code == 200, r.data
        a.refresh_from_db()
        assert a.documentos_processo == [] and a.ultima_escola == 'Escola Primária Anterior'

    def test_ano_e_documento_invalidos_sao_recusados(self, cenario):
        assert _matricular(cenario, ultima_escola_ano='25').status_code == 400
        assert _matricular(cenario, documentos_processo=['OUTRA_COISA']).status_code == 400

@pytest.mark.django_db
class TestRepetente:
    def test_nao_repetente_frequenta_todas(self, cenario):
        r = _matricular(cenario)
        assert r.status_code == 201, r.data
        a = Aluno.objects.get(id=r.data['data']['id'])
        assert a.repetente is False and all(cursa(a, d) for d in cenario['discs'].values())

    def test_repetente_tem_de_escolher_e_so_frequenta_as_escolhidas(self, cenario):
        assert _matricular(cenario, repetente=True, disciplinas_inscritas=[]).status_code == 400
        mat = cenario['discs']['Matemática']
        r = _matricular(cenario, repetente=True, disciplinas_inscritas=[str(mat.id)])
        assert r.status_code == 201, r.data
        assert [d['nome'] for d in r.data['data']['disciplinas_inscritas']] == ['Matemática']
        a = Aluno.objects.get(id=r.data['data']['id'])
        assert cursa(a, mat) and not cursa(a, cenario['discs']['História'])
        a.classe = '9ª Classe'          # mudou de classe: a escolha deixa de valer
        assert cursa(a, cenario['discs']['História'])

    def test_disciplina_de_outra_escola_nao_entra(self, cenario):
        outra = Escola.objects.create(nome='Outra', nif_cnpj='NUIT_OUT', email='o@sige.mz', status='ATIVA')
        alheia = Disciplina.objects.create(escola=outra, nome='Alheia', codigo='X-8', classe='8ª Classe')
        assert _matricular(cenario, repetente=True, disciplinas_inscritas=[str(alheia.id)]).status_code == 400

    def test_detecta_reprovadas_de_ano_terminado(self, cenario):
        turma = Turma.objects.create(escola=cenario['escola'], nome='A', grau_ano='8ª Classe', ano_letivo='2025')
        a = _aluno(cenario, turma=turma, numero_documento='110100999999M')
        for nome, nota in (('Matemática', 7), ('Português', 14)):
            Nota.objects.create(escola=cenario['escola'], aluno=a, turma=turma, disciplina=cenario['discs'][nome],
                                periodo='1_TRIMESTRE', teste1=nota, teste2=nota, trabalho=nota,
                                avaliacao_trimestral=nota)
        url = f'{URL_ALUNOS}disciplinas-inscricao/?classe=8ª Classe&numero_documento=110100999999M'
        r = cenario['secretaria'].get(url)
        assert r.status_code == 200 and r.data['historico'] is True
        assert [d['nome'] for d in r.data['data'] if d['reprovou']] == ['Matemática']
        assert len(r.data['data']) == 3

    def test_caderneta_e_pauta_ignoram_quem_nao_frequenta(self, cenario):
        from apps.pautas.views import consolidar_dados_turma
        turma = Turma.objects.create(escola=cenario['escola'], nome='B', grau_ano='8ª Classe', ano_letivo='2026')
        mat = cenario['discs']['Matemática']
        a = _aluno(cenario, turma=turma, repetente=True, repetencia_classe='8ª Classe',
                   disciplinas_inscritas=[{'id': str(mat.id), 'nome': mat.nome, 'codigo': mat.codigo}])
        Nota.objects.create(escola=cenario['escola'], aluno=a, turma=turma, disciplina=mat, periodo='1_TRIMESTRE',
                            teste1=14, teste2=14, trabalho=14, avaliacao_trimestral=14)
        linha = consolidar_dados_turma(turma, '1_TRIMESTRE', '2026')['dados_alunos'][0]
        assert linha['resultado'] == 'Aprovado'
        r = cenario['secretaria'].get(f'{URL_ALUNOS}?turma_id={turma.id}&disciplina_id={cenario["discs"]["História"].id}')
        lista = r.data.get('results', r.data.get('data'))
        assert lista == []


@pytest.mark.django_db
class TestDocumentosIdentificacao:
    def _enviar(self, cliente, titular, ident=None, nome='bi.pdf', conteudo=PDF):
        corpo = {'titular': titular, 'tipo': 'Bilhete de Identidade', 'ficheiro': SimpleUploadedFile(nome, conteudo)}
        if ident:
            corpo['id'] = str(ident)
        return cliente.post(URL_DOCS, corpo, format='multipart')

    def test_professor_carrega_e_secretaria_ve_e_exporta(self, cenario):
        p = Professor.objects.create(escola=cenario['escola'], nome='Docente', email='d@sige.mz', especialidade='Mat')
        conta = Usuario.objects.get(professor_id=p.id, role='PROFESSOR')
        conta.senha_redefinida = True
        conta.save()
        prof = APIClient()
        prof.force_authenticate(conta)
        r = self._enviar(prof, 'eu')
        assert r.status_code == 201, r.data
        doc = r.data['data']['id']
        assert len(cenario['secretaria'].get(f'{URL_DOCS}?titular=professor&id={p.id}').data['data']) == 1
        baixado = cenario['secretaria'].get(f'{URL_DOCS}{doc}/')
        assert baixado.content == PDF and 'attachment' in baixado['Content-Disposition']
        z = cenario['secretaria'].get(f'{URL_DOCS}exportar?titular=pessoal')
        assert len(zipfile.ZipFile(io.BytesIO(z.content)).namelist()) == 1
        outro = cenario['cliente']('PROFESSOR', 'outro.rep@sige.mz')
        assert outro.get(f'{URL_DOCS}{doc}/').status_code == 404
        assert outro.get(f'{URL_DOCS}?titular=professor&id={p.id}').status_code == 403
        assert prof.delete(f'{URL_DOCS}{doc}/').status_code == 200

    def test_aluno_de_outra_escola_e_formato_perigoso(self, cenario):
        a = _aluno(cenario)
        assert self._enviar(cenario['secretaria'], 'aluno', a.id).status_code == 201
        assert self._enviar(cenario['secretaria'], 'aluno', a.id, 'x.html', b'<script></script>').status_code == 400
        assert self._enviar(cenario['secretaria'], 'aluno', a.id, 'x.pdf', b'<script></script>').status_code == 400
        outra = Escola.objects.create(nome='Outra2', nif_cnpj='NUIT_OUT2', email='o2@sige.mz', status='ATIVA')
        u = Usuario.objects.create_user(email='s2@sige.mz', password='SchoolPass2026!', role='SECRETARIA', nome='S2', escola=outra)
        c = APIClient()
        c.force_authenticate(u)
        assert c.get(f'{URL_DOCS}?titular=aluno&id={a.id}').status_code == 403


class TestFotoMeioCorpo:
    def test_corpo_inteiro_e_sem_rosto_sao_recusados(self):
        assert foto_meio_corpo.avaliar_rostos(1000, [(0, 0, 100, 110)]) == foto_meio_corpo.MSG_CORPO_INTEIRO
        assert foto_meio_corpo.avaliar_rostos(1000, []) == foto_meio_corpo.MSG_SEM_ROSTO
        assert foto_meio_corpo.avaliar_rostos(1000, [(0, 0, 260, 270)]) is None
        assert foto_meio_corpo.verificar_foto('data:image/png;base64,iVBORw0KGgo=') == foto_meio_corpo.MSG_INVALIDA

    @pytest.mark.django_db
    def test_foto_recusada_nao_e_gravada(self, cenario, monkeypatch):
        monkeypatch.setattr(foto_meio_corpo, 'verificar_foto', lambda f: foto_meio_corpo.MSG_CORPO_INTEIRO)
        r = _matricular(cenario, foto_base64='data:image/png;base64,iVBORw0KGgo=')
        assert r.status_code == 400 and not Aluno.objects.filter(nome='Novo').exists()
