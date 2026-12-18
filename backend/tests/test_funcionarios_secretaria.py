"""Funcionários da Secretaria: painel exclusivo da Direcção da Escola."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola

URL = '/api/v1/escola-admin/funcionarios-secretaria'
FICHA = {'genero': 'F', 'data_nascimento': '1990-05-12', 'naturalidade_provincia': 'Gaza', 'naturalidade': 'Xai-Xai',
         'nome_pai': 'Pai Teste', 'nome_mae': 'Mae Teste', 'tipo_documento': 'Bilhete de Identidade', 'numero_documento': 'BI1234567',
         'categoria': 'Técnico', 'area_formacao': 'Gestao', 'nuit': '123456789', 'deficiencia': ''}


@pytest.fixture(autouse=True)
def _foto_de_teste_aceite(monkeypatch):
    monkeypatch.setattr('common.utils.foto_meio_corpo.verificar_foto', lambda foto: None)


@pytest.fixture
def cenario(db):
    a = Escola.objects.create(nome='Escola A Teste', nif_cnpj='NUIT_FS_A', email='a@sige.mz', status='ATIVA')
    b = Escola.objects.create(nome='Escola B Teste', nif_cnpj='NUIT_FS_B', email='b@sige.mz', status='ATIVA')

    def cliente(role, escola, email):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=role, escola=escola)
        c = APIClient()
        c.force_authenticate(u)
        return c

    return {
        'a': a, 'b': b,
        'director': cliente('DIRECTOR_ESCOLA', a, 'dir.fs@sige.mz'),
        'dap': cliente('DAP', a, 'dap.fs@sige.mz'),
        'chefe': cliente('CHEFE_SECRETARIA', a, 'chefe.fs@sige.mz'),
        'secretaria': cliente('SECRETARIA', a, 'secr.fs@sige.mz'),
        'professor': cliente('PROFESSOR', a, 'prof.fs@sige.mz'),
        'dir_b': cliente('DIRECTOR_ESCOLA', b, 'dir.b.fs@sige.mz'),
        'secr_b': cliente('SECRETARIA', b, 'secr.b.fs@sige.mz'),
    }


@pytest.mark.django_db
class TestFuncionariosSecretaria:
    def test_secretaria_cadastra_direccao_so_consulta(self, cenario):
        corpo = {'nome': 'Fulano de Tal', 'funcao': 'Administrativo', **FICHA}
        for quem in ('director', 'dap', 'chefe', 'secretaria'):
            assert cenario[quem].get(URL).status_code == 200
        assert cenario['director'].get(URL).data['pode_cadastrar'] is False
        assert cenario['secretaria'].get(URL).data['pode_cadastrar'] is True
        assert cenario['professor'].get(URL).status_code == 403
        for quem in ('director', 'dap', 'professor'):
            assert cenario[quem].post(URL, corpo, format='json').status_code == 403
        assert cenario['chefe'].post(URL, corpo, format='json').status_code == 201
        uid = Usuario.objects.get(nome='Fulano de Tal').id
        assert cenario['director'].patch(f'{URL}/{uid}', {'ativo': False}, format='json').status_code == 403

    def test_regista_com_codigo_e_senha_inicial(self, cenario):
        r = cenario['secretaria'].post(URL, {'nome': 'Ana Maria Cossa', 'funcao': 'Administrativo', 'telefone': '841234567', **FICHA}, format='json')
        assert r.status_code == 201
        u = Usuario.objects.get(id=r.data['data']['id'])
        assert u.role == 'SECRETARIA' and u.escola_id == cenario['a'].id and u.funcao == 'Administrativo'
        assert u.codigo_acesso and u.codigo_acesso.startswith(f'{cenario["a"].codigo_escola}.')
        assert u.check_password('841234567')       # senha inicial = telefone do funcionário

    def test_chefe_nao_se_cadastra_aqui(self, cenario):
        r = cenario['secretaria'].post(URL, {'nome': 'Rosa Langa', 'funcao': 'Chefe da Secretaria', **FICHA}, format='json')
        assert r.status_code == 400
        chefe = Usuario.objects.get(email='chefe.fs@sige.mz')
        assert cenario['secretaria'].patch(f'{URL}/{chefe.id}', {'ativo': False}, format='json').status_code == 403
    def test_varios_funcionarios_e_lista_so_da_escola(self, cenario):
        for n in ('Pedro Mondlane', 'Lina Sitoe'):
            assert cenario['secretaria'].post(URL, {'nome': n, 'funcao': 'Administrativo', **FICHA}, format='json').status_code == 201
        cenario['secr_b'].post(URL, {'nome': 'Funcionario Escola B', 'funcao': 'Arquivista', **FICHA}, format='json')
        nomes = {x['nome'] for x in cenario['director'].get(URL).data['data']}
        assert {'Pedro Mondlane', 'Lina Sitoe'} <= nomes and 'Funcionario Escola B' not in nomes

    def test_editar_desactivar_e_isolamento(self, cenario):
        uid = cenario['secretaria'].post(URL, {'nome': 'Carlos Tembe', 'funcao': 'Escriturário', **FICHA}, format='json').data['data']['id']
        r = cenario['secretaria'].patch(f'{URL}/{uid}', {'nome': 'Carlos Tembe Jr', 'funcao': 'Arquivista', **FICHA}, format='json')
        assert r.status_code == 200 and r.data['data']['funcao'] == 'Arquivista'
        assert cenario['secretaria'].patch(f'{URL}/{uid}', {'ativo': False}, format='json').data['data']['ativo'] is False
        assert cenario['secr_b'].patch(f'{URL}/{uid}', {'ativo': True}, format='json').status_code == 404

    def test_validacoes(self, cenario):
        assert cenario['secretaria'].post(URL, {'nome': 'Ab', 'funcao': 'Administrativo', **FICHA}, format='json').status_code == 400
        assert cenario['secretaria'].post(URL, {'nome': 'Nome Valido', 'funcao': '', **FICHA}, format='json').status_code == 400
        assert cenario['secretaria'].post(URL, {'nome': 'Nome Valido', 'funcao': 'X', 'telefone': '84abc', **FICHA}, format='json').status_code == 400

    def test_ficha_pessoal_completa_e_foto_opcional(self, cenario):
        foto = 'data:image/jpeg;base64,/9j/4AAQSkZJRg=='
        r = cenario['secretaria'].post(URL, {'nome': 'Maria Tivane', 'funcao': 'Arquivista', **FICHA, 'deficiencia': 'Deficiência visual', 'foto_base64': foto}, format='json')
        assert r.status_code == 201
        d = r.data['data']
        assert d['genero'] == 'F' and d['data_nascimento'] == '1990-05-12' and d['nome_mae'] == 'Mae Teste' and d['deficiencia'] == 'Deficiência visual' and d['tem_foto'] is True
        assert 'foto_base64' not in d
        assert cenario['director'].get(f"{URL}/{d['id']}").data['data']['foto_base64'] == foto
        # sem fotografia continua válido; editar sem enviar a foto não a apaga
        sem = cenario['secretaria'].post(URL, {'nome': 'Sem Foto Teste', 'funcao': 'Arquivista', **FICHA}, format='json')
        assert sem.status_code == 201 and sem.data['data']['tem_foto'] is False
        cenario['secretaria'].patch(f"{URL}/{d['id']}", {'nome': 'Maria Tivane', 'funcao': 'Arquivista', **FICHA}, format='json')
        assert cenario['director'].get(f"{URL}/{d['id']}").data['data']['tem_foto'] is True

    def test_ficha_validacoes(self, cenario):
        base = {'nome': 'Pessoa Valida', 'funcao': 'Arquivista', **FICHA}
        for alteracao in ({'genero': 'X'}, {'data_nascimento': '2999-01-01'}, {'data_nascimento': 'abc'}, {'nuit': '12345'},
                          {'nuit': '12345678a'}, {'deficiencia': 'ZZ'}, {'categoria': 'Inventada'}, {'naturalidade': 'Maputo-Distrito-Falso'}, {'naturalidade_provincia': 'Gaza', 'naturalidade': 'Lichinga'}, {'tipo_documento': 'Cartao Qualquer'}, {'numero_documento': ''}, {'numero_documento': '!!'}, {'foto_base64': 'data:text/html;base64,AAAA'},
                          {'naturalidade': ''}, {'categoria': ''}, {'nome_mae': ''}):
            assert cenario['secretaria'].post(URL, {**base, **alteracao}, format='json').status_code == 400, alteracao
    def test_catalogos_geridos_pela_direccao(self, cenario):
        d, sec = cenario['director'], cenario['secretaria']
        cats = d.get('/api/v1/escola-admin/categorias-funcionais').data['data']
        assert {'Auxiliar', 'Assistente Técnico', 'DN1', 'Especialista de Educação'} <= {c['nome'] for c in cats}
        defs = d.get('/api/v1/escola-admin/tipos-deficiencia').data['data']
        assert 'Deficiência visual' in {x['nome'] for x in defs}
        # a Secretaria não gere catálogos, mas lê as opções
        assert sec.get('/api/v1/escola-admin/categorias-funcionais').status_code == 403
        assert sec.post('/api/v1/escola-admin/categorias-funcionais', {'nome': 'X Teste'}, format='json').status_code == 403
        op = sec.get('/api/v1/escola-admin/opcoes-ficha').data['data']
        assert 'Técnico' in op['categorias_secretaria'] and 'DN1' not in op['categorias_secretaria'] and 'DN1' in op['categorias_professor']
        assert 'Certidão de Nascimento' in op['tipos_documento']
        # nova categoria: usável; desactivada: recusada
        nova = d.post('/api/v1/escola-admin/categorias-funcionais', {'nome': 'Arquivista Principal', 'aplica_a': 'SECRETARIA'}, format='json')
        assert nova.status_code == 201
        assert d.post('/api/v1/escola-admin/categorias-funcionais', {'nome': 'arquivista principal'}, format='json').status_code == 400
        ok = sec.post(URL, {'nome': 'Pessoa Categoria', 'funcao': 'Arquivista', **FICHA, 'categoria': 'Arquivista Principal'}, format='json')
        assert ok.status_code == 201
        cid = nova.data['data']['id']
        assert d.patch(f'/api/v1/escola-admin/categorias-funcionais/{cid}', {'ativo': False}, format='json').data['data']['ativo'] is False
        assert sec.post(URL, {'nome': 'Outra Pessoa', 'funcao': 'Arquivista', **FICHA, 'categoria': 'Arquivista Principal'}, format='json').status_code == 400
        # nova deficiência
        assert d.post('/api/v1/escola-admin/tipos-deficiencia', {'nome': 'Autismo'}, format='json').status_code == 201
        assert sec.post(URL, {'nome': 'Pessoa Defic', 'funcao': 'Arquivista', **FICHA, 'deficiencia': 'Autismo'}, format='json').status_code == 201

    def test_dados_adicionais_opcionais(self, cenario):
        extra = {'documento_validade': '2030-01-01', 'documento_local_emissao': 'Maputo', 'estado_civil': 'Casado(a)', 'habilitacoes': 'Licenciatura',
                 'data_admissao': '2015-02-01', 'morada': 'Bairro Central', 'numero_inss': '123', 'contacto_emergencia': 'Mae 840000000'}
        r = cenario['secretaria'].post(URL, {'nome': 'Com Extras', 'funcao': 'Arquivista', **FICHA, **extra}, format='json')
        assert r.status_code == 201 and r.data['data']['habilitacoes'] == 'Licenciatura' and r.data['data']['documento_validade'] == '2030-01-01'
        assert cenario['secretaria'].post(URL, {'nome': 'Extras Mal', 'funcao': 'Arquivista', **FICHA, 'estado_civil': 'xx'}, format='json').status_code == 400

@pytest.mark.django_db
class TestExportarFuncionarios:
    @staticmethod
    def _logo(cenario):
        import base64, io
        from PIL import Image
        b = io.BytesIO()
        Image.new('RGB', (20, 20), (30, 58, 138)).save(b, 'PNG')
        a = cenario['a']  # os clientes autenticados partilham esta instância
        a.usar_emblema_nacional = False
        a.logo_base64 = 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
        a.save()
        # clientes novos: a escola do utilizador autenticado é lida de novo, já com o logótipo
        for chave, email in (('director', 'dir.fs@sige.mz'), ('dap', 'dap.fs@sige.mz'), ('secretaria', 'secr.fs@sige.mz')):
            c = APIClient()
            c.force_authenticate(Usuario.objects.get(email=email))
            cenario[chave] = c

    def _criar(self, cenario):
        self._logo(cenario)
        nomes = ('Ana Maria dos Santos Cossa Mondlane Tembe', 'Pedro Langa')
        for n in nomes:
            assert cenario['secretaria'].post(URL, {'nome': n, 'funcao': 'Administrativo', 'telefone': '841234567', **FICHA}, format='json').status_code == 201
        cenario['secr_b'].post(URL, {'nome': 'Funcionario Escola B', 'funcao': 'Arquivista', **FICHA}, format='json')
        return nomes

    def test_so_direccao_e_secretaria_exportam(self, cenario):
        assert cenario['professor'].get(f'{URL}/exportar?formato=pdf').status_code == 403
        assert cenario['director'].get(f'{URL}/exportar?formato=docx').status_code == 400

    def test_pdf_e_xlsx_com_dados_so_da_escola(self, cenario):
        import io
        from openpyxl import load_workbook
        self._criar(cenario)
        assert cenario['dap'].get(f'{URL}/exportar?formato=pdf').status_code == 409  # o carimbo tem de ser decidido (sim|nao)
        r = cenario['dap'].get(f'{URL}/exportar?formato=pdf&carimbo=nao')
        assert r.status_code == 200 and r.content[:4] == b'%PDF'
        r = cenario['dap'].get(f'{URL}/exportar?formato=xlsx&carimbo=nao')
        assert r.status_code == 200
        ws = load_workbook(io.BytesIO(r.content)).active
        texto = ' '.join(str(c.value) for linha in ws.iter_rows() for c in linha if c.value)
        assert 'Ana Maria dos Santos Cossa Mondlane Tembe' in texto and 'Pedro Langa' in texto
        assert 'Funcionario Escola B' not in texto
        assert 'BI1234567' in texto and 'Xai-Xai, Gaza' in texto
        # a senha inicial (código de acesso) e a fotografia nunca saem no documento
        for u in Usuario.objects.filter(escola=cenario['a'], role__in=('SECRETARIA', 'CHEFE_SECRETARIA')):
            assert u.codigo_acesso not in texto
        fonte = {c.font.name for linha in ws.iter_rows() for c in linha if c.value}
        assert fonte == {'Times New Roman'}

    def test_filtros_do_ecra(self, cenario):
        import io
        from openpyxl import load_workbook
        self._criar(cenario)
        Usuario.objects.filter(nome='Pedro Langa').update(ativo=False)
        r = cenario['director'].get(f'{URL}/exportar?formato=xlsx&estado=1&q=Ana&carimbo=nao')
        assert r.status_code == 200, r.content[:300]
        ws = load_workbook(io.BytesIO(r.content)).active
        texto = ' '.join(str(c.value) for linha in ws.iter_rows() for c in linha if c.value)
        assert 'Ana Maria' in texto and 'Pedro Langa' not in texto

    def test_sem_funcionarios_mostra_estado_vazio(self, cenario):
        import io
        from openpyxl import load_workbook
        self._logo(cenario)
        Usuario.objects.filter(escola=cenario['a'], role__in=('SECRETARIA', 'CHEFE_SECRETARIA')).delete()
        r = cenario['director'].get(f'{URL}/exportar?formato=xlsx&carimbo=nao')
        ws = load_workbook(io.BytesIO(r.content)).active
        assert 'Sem funcionários' in ' '.join(str(c.value) for linha in ws.iter_rows() for c in linha if c.value)
        assert cenario['director'].get(f'{URL}/exportar?formato=pdf&carimbo=nao').content[:4] == b'%PDF'
    def test_sem_logotipo_nao_emite(self, cenario):
        Escola.objects.filter(id=cenario['a'].id).update(usar_emblema_nacional=False, logo_base64='')
        c = APIClient()
        c.force_authenticate(Usuario.objects.get(email='dir.fs@sige.mz'))
        cenario['director'] = c
        assert cenario['director'].get(f'{URL}/exportar?formato=pdf').status_code == 409
