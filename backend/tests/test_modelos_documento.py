"""Modelos de documentos importados (Word/PDF) e Boletim de Matrícula."""
import io

import docx
import pymupdf
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.documentos.services import modelos_documento as motor
from apps.pagamentos.models import Pagamento
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

VALORES = {'nome_completo': 'Aluno Exemplo', 'turma': '10ª A', 'classe': '10ª', 'pai': 'Pai Exemplo',
           'mae': 'Mãe Exemplo', 'data_nascimento': '15/05/2009'}


def _docx(*paragrafos, celulas=(), disciplinas=0):
    d = docx.Document()
    for p in paragrafos:
        d.add_paragraph(p)
    if celulas:
        t = d.add_table(rows=0, cols=2)
        for rotulo in celulas:
            t.add_row().cells[0].text = rotulo
    if disciplinas:
        t = d.add_table(rows=1 + disciplinas, cols=3)
        for celula, texto in zip(t.rows[0].cells, ('N.º', 'Disciplina', 'Média')):
            celula.text = texto
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def _texto(dados):
    d = docx.Document(io.BytesIO(dados))
    return '\n'.join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


def _pdf(*linhas):
    d = pymupdf.open()
    pagina = d.new_page()
    for i, linha in enumerate(linhas):
        pagina.insert_text((50, 80 + 30 * i), linha, fontname='tiro', fontsize=12)
    return d.tobytes()


def _texto_pdf(dados):
    with pymupdf.open(stream=dados, filetype='pdf') as d:
        return '\n'.join(p.get_text() for p in d)


def test_word_etiquetas_celulas_e_marcadores():
    dados = _docx('Nome do aluno: ______________   Turma: _______', 'Classe:', 'Declara-se que {{nome_completo}} nasceu em «Data de nascimento».',
                  'Assinatura do Encarregado: ____________', 'Cor preferida: ________',
                  celulas=('Nome do Pai', 'Nome da Mãe:'))
    saida, campos, desconhecidos, _ = motor.preencher_docx(dados, 'MATRICULA', VALORES)
    texto = _texto(saida)
    assert 'Nome do aluno: Aluno Exemplo   Turma: 10ª A' in texto
    assert 'Classe: 10ª' in texto
    assert 'Declara-se que Aluno Exemplo nasceu em 15/05/2009.' in texto
    assert 'Pai Exemplo' in texto and 'Mãe Exemplo' in texto
    assert 'Assinatura do Encarregado: ____________' in texto   # linhas de assinatura ficam livres
    assert desconhecidos == ['Cor preferida']
    assert {'nome_completo', 'turma', 'classe', 'pai', 'mae', 'data_nascimento'} <= set(campos)


def test_campo_sem_registo_fica_em_branco_para_preencher_a_mao():
    saida = motor.preencher_docx(_docx('Nome do pai: __________', 'NUIT: __________'), 'MATRICULA', {})[0]
    assert _texto(saida).strip() == 'Nome do pai: __________\nNUIT: __________'


def test_word_tabela_de_disciplinas_cresce_e_marca_negativas():
    disciplinas = [{'nome': 'Matemática', 'media_anual': 8}, {'nome': 'Física', 'media_anual': 14}]
    saida, _, _, tem_tabela = motor.preencher_docx(_docx(disciplinas=1), 'DECLARACAO', {}, disciplinas)
    assert tem_tabela
    tabela = docx.Document(io.BytesIO(saida)).tables[0]
    assert [c.text for c in tabela.rows[1].cells] == ['1', 'Matemática', '8']
    assert [c.text for c in tabela.rows[2].cells] == ['2', 'Física', '14']
    assert 'C00000' in tabela.rows[1].cells[2]._tc.xml and 'C00000' not in tabela.rows[2].cells[2]._tc.xml


def test_pdf_preenche_as_linhas_em_branco():
    dados = _pdf('BOLETIM DE MATRICULA', 'Nome: ______________________  Turma: ________', 'Nome da mãe: ____________________')
    saida, campos, _, _ = motor.preencher_pdf(dados, 'MATRICULA', VALORES)
    texto = _texto_pdf(saida)
    assert 'Aluno Exemplo' in texto and '10ª A' in texto and 'Mãe Exemplo' in texto
    assert set(campos) == {'nome_completo', 'turma', 'mae'}
    assert motor.detectar_tipo(dados) == 'MATRICULA'


def test_recusa_pdf_digitalizado_formato_estranho_e_ficheiro_sem_campos():
    vazio = pymupdf.open()
    vazio.new_page()
    with pytest.raises(ValueError, match='imagem digitalizada'):
        motor.analisar(vazio.tobytes(), 'FICHA')
    with pytest.raises(ValueError, match='Word'):
        motor.analisar(b'isto nao e um documento', 'FICHA')
    with pytest.raises(ValueError, match='nenhum campo'):
        motor.analisar(_docx('Texto corrido sem nada para preencher.'), 'FICHA')


def test_modelo_base_e_reconhecido_por_inteiro():
    for tipo in motor.TIPOS:
        dados = motor.modelo_base_docx(tipo)
        formato, campos, desconhecidos, _ = motor.analisar(dados, tipo)
        assert formato == 'docx' and 'nome_completo' in campos and not desconhecidos, (tipo, desconhecidos)


@pytest.mark.django_db
class TestModelosApi:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_TESTE_MODELOS', preco=1, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola de Teste', nif_cnpj='TESTE-MOD', email='a@escola.test', provincia='Inhambane',
                                            distrito='Massinga', status='ATIVA', plano=plano)
        self.outra = Escola.objects.create(nome='Outra Escola', nif_cnpj='TESTE-MOD-2', email='b@escola.test', status='ATIVA', plano=plano)
        turma = Turma.objects.create(escola=self.escola, nome='10ª A', grau_ano='10ª', turno='DIURNO', sala='1')
        self.aluno = Aluno.objects.create(escola=self.escola, turma=turma, matricula='TESTE-001', nome='Aluno',
                                          apelido='Exemplo', data_nascimento='2009-05-15', genero='M',
                                          nome_responsavel='Encarregado Exemplo')
        self.admin = self._cliente('ADMIN_ESCOLA', 'a')

    def _cliente(self, role, chave, escola=None, **extra):
        u = Usuario.objects.create_user(email=f'{chave}@teste.test', password='Xx123456!x', role=role,
                                        escola=escola or self.escola, codigo_acesso=f'TESTE-{chave}', **extra)
        c = APIClient()
        c.force_authenticate(user=u)
        return c

    def _importar(self, cliente, tipo, dados, nome='modelo.docx'):
        return cliente.post(f'/api/v1/impressao/modelos/{tipo}', {'ficheiro': SimpleUploadedFile(nome, dados)},
                            format='multipart')

    def test_boletim_de_matricula_automatico(self):
        r = self.admin.get(f'/api/v1/impressao/matricula/{self.aluno.id}/pdf?carimbo=nao')
        assert r.status_code == 200
        texto = _texto_pdf(r.content)
        assert 'BOLETIM DE MATRÍCULA' in texto and 'ALUNO EXEMPLO' in texto.upper()
        assert '15/05/2009' in texto and 'Encarregado Exemplo' in texto

    def test_boletim_completo_e_cheio_cabe_numa_pagina(self):
        import base64
        from PIL import Image
        foto = io.BytesIO()
        Image.new('RGB', (360, 480), (200, 200, 200)).save(foto, 'JPEG')
        longo = 'Nome muito comprido de teste ' * 6
        Aluno.objects.filter(pk=self.aluno.pk).update(
            foto_base64='data:image/jpeg;base64,' + base64.b64encode(foto.getvalue()).decode(),
            necessidade_especial='DV', pai=longo, mae=longo, local_residencia=longo[:120],
            encarregado_profissao='Professor', encarregado_parentesco='PAI', repetente=True, repetencia_classe='10ª',
            disciplinas_inscritas=[{'id': str(i), 'nome': f'Disciplina de teste número {i}', 'codigo': ''} for i in range(1, 41)])
        self.aluno.refresh_from_db()
        r = self.admin.get(f'/api/v1/impressao/matricula/{self.aluno.id}/pdf?carimbo=nao')
        assert r.status_code == 200
        with pymupdf.open(stream=r.content, filetype='pdf') as d:
            assert d.page_count == 1
            assert d[0].get_images()
        texto = _texto_pdf(r.content)
        assert 'Tipo de Deficiência' in texto and 'Deficiência visual' in texto
        assert 'Disciplina de teste número 40' in texto and '(REPETENTE)' in texto
        assert 'O Director da Escola' in texto

    def test_modelo_base_e_previsualizacao_nao_pedem_carimbo(self):
        base = self.admin.get('/api/v1/impressao/modelos/MATRICULA/base/')
        assert base.status_code == 200 and base.content[:2] == b'PK'
        assert self._importar(self.admin, 'FICHA', _pdf('Nome: ______________'), 'ficha.pdf').status_code == 201
        previa = self.admin.get('/api/v1/impressao/modelos/FICHA/previsualizar/')
        assert previa.status_code == 200 and '«Nome completo' in _texto_pdf(previa.content)

    def test_importar_detecta_tipo_activa_e_alterna(self, monkeypatch):
        from apps.escudo.services import conversao
        monkeypatch.setattr(conversao, 'docx_para_pdf', lambda dados: _pdf(_texto(dados).replace('\n', ' | ')))
        r = self._importar(self.admin, 'AUTO', _docx('BOLETIM DE MATRÍCULA', 'Nome: ________', 'Turma: ______'))
        assert r.status_code == 201, r.content
        dados = r.json()['data']
        assert dados['tipo'] == 'MATRICULA' and dados['modo'] == 'IMPORTADO'
        assert {c['campo'] for c in dados['importado']['campos']} == {'nome_completo', 'turma'}

        url = f'/api/v1/impressao/matricula/{self.aluno.id}/pdf?carimbo=nao'
        assert 'Nome: Aluno Exemplo | Turma: 10ª A' in _texto_pdf(self.admin.get(url).content)

        r = self.admin.patch('/api/v1/impressao/modelos/MATRICULA', {'activo': False}, format='json')
        assert r.json()['data']['modo'] == 'AUTOMATICO'
        assert 'ENCARREGADO DE EDUCAÇÃO' in _texto_pdf(self.admin.get(url).content)

        assert self.admin.delete('/api/v1/impressao/modelos/MATRICULA').json()['data']['importado'] is None

    def test_modelo_e_de_cada_escola(self):
        self._importar(self.admin, 'MATRICULA', _docx('Nome: ______'))
        outra = self._cliente('ADMIN_ESCOLA', 'b', escola=self.outra)
        lista = {m['tipo']: m for m in outra.get('/api/v1/impressao/modelos').json()['data']}
        assert lista['MATRICULA']['importado'] is None

    def test_quem_pode_gerir(self):
        professor = self._cliente('PROFESSOR', 'p')
        assert self._importar(professor, 'MATRICULA', _docx('Nome: ______')).status_code == 403
        financeiro = self._cliente('FINANCEIRO', 'f')
        assert self._importar(financeiro, 'MATRICULA', _docx('Nome: ______')).status_code == 403
        assert self._importar(financeiro, 'RECIBO', _docx('Nome: ______', 'Valor: _____')).status_code == 201

    def test_aluno_so_descarrega_com_autorizacao(self):
        aluno = self._cliente('ALUNO', 'al', aluno_id=self.aluno.id)
        url = f'/api/v1/impressao/matricula/{self.aluno.id}/pdf'
        assert aluno.get(url).status_code == 403
        self.escola.portal_exportacao_pdf = True
        self.escola.portal_exportacao_documentos = ['MATRICULA']
        self.escola.save()
        assert aluno.get(url).status_code == 200
        assert aluno.get('/api/v1/impressao/modelos').status_code == 403
        assert self._importar(aluno, 'MATRICULA', _docx('Nome: ______')).status_code == 403

    def test_recibo_importado_so_para_pagamentos_liquidados(self):
        def pagamento(mes, status, **extra):
            return Pagamento.objects.create(escola=self.escola, aluno=self.aluno, descricao='Propina', valor=1500,
                                            mes_referencia=mes, status=status, data_vencimento=timezone.now(), **extra)

        pago = pagamento('2026-02', 'PAGO', valor_pago=1500, data_pagamento=timezone.now(), metodo_pagamento='MPESA')
        por_pagar = pagamento('2026-03', 'PENDENTE', valor_pago=0)
        cancelado = pagamento('2026-04', 'CANCELADO', valor_pago=0)
        assert self._importar(self.admin, 'RECIBO', _pdf('RECIBO ESCOLAR', 'Nome: ___________________', 'Valor: ___________'),
                              'recibo.pdf').status_code == 201

        def texto(identificador):
            return _texto_pdf(self.admin.get(f'/api/v1/impressao/recibo/{identificador}/pdf?carimbo=nao').content)

        assert 'RECIBO ESCOLAR' in texto(pago.id) and '1500,00 MZN' in texto(pago.id)
        assert 'NÃO PAGO' in texto(por_pagar.id) and 'RECIBO ESCOLAR' not in texto(por_pagar.id)
        assert 'RECIBO ESCOLAR' in texto(self.aluno.id)   # pedido pelo aluno: o pago, não a cobrança pendente
        assert self.admin.get(f'/api/v1/impressao/recibo/{cancelado.id}/pdf?carimbo=nao').status_code == 404
        dados = self.admin.get(f'/api/v1/impressao/recibo/{pago.id}/').json()['data']
        assert dados['modelo_importado'] is True and dados['aluno']['encarregado'] == 'Encarregado Exemplo'
        # Em duplicado: o modelo importado sai duas vezes numa só página
        duas = texto(f'{pago.id}'), self.admin.get(f'/api/v1/impressao/recibo/{pago.id}/pdf?duplicado=1&carimbo=nao')
        assert duas[1].status_code == 200 and duas[0].count('RECIBO ESCOLAR') == 1
        assert _texto_pdf(duas[1].content).count('RECIBO ESCOLAR') == 2

    def test_declaracao_pelo_modelo_importado_individual_e_turma(self):
        assert self._importar(self.admin, 'DECLARACAO', _pdf('DECLARACAO DA NOSSA ESCOLA', 'Nome: ____________________'),
                              'declaracao.pdf').status_code == 201
        for url in (f'/api/v1/impressao/declaracao/{self.aluno.id}/pdf?carimbo=nao',
                    f'/api/v1/impressao/lote/turma/{self.aluno.turma_id}/pdf?tipo=DECLARACAO&carimbo=nao'):
            r = self.admin.get(url)
            assert r.status_code == 200, r.content
            texto = _texto_pdf(r.content)
            assert 'DECLARACAO DA NOSSA ESCOLA' in texto and 'Aluno Exemplo' in texto

    def test_lote_de_boletins_de_matricula(self):
        r = self.admin.get(f'/api/v1/impressao/lote/turma/{self.aluno.turma_id}/pdf?tipo=MATRICULA&carimbo=nao')
        assert r.status_code == 200 and 'BOLETIM DE MATRÍCULA' in _texto_pdf(r.content)

    def test_recibo_automatico_mostra_o_encarregado(self):
        from apps.documentos.services.pdf_service import gerar_recibo_pdf
        p = Pagamento.objects.create(escola=self.escola, aluno=self.aluno, descricao='Propina', valor=10,
                                     mes_referencia='2026-05', status='PENDENTE', data_vencimento=timezone.now())
        texto = _texto_pdf(gerar_recibo_pdf(p, self.escola))
        assert 'Encarregado Exemplo' in texto and 'None' not in texto
