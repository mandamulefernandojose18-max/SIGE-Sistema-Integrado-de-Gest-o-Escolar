"""Funcionários da Secretaria: painel exclusivo da Direcção da Escola."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola

URL = '/api/v1/escola-admin/funcionarios-secretaria'
FICHA = {'genero': 'F', 'data_nascimento': '1990-05-12', 'naturalidade': 'Maputo', 'nome_pai': 'Pai Teste', 'nome_mae': 'Mae Teste',
         'categoria': 'Tecnico Administrativo', 'area_formacao': 'Gestao', 'nuit': '123456789', 'deficiencia': ''}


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
    }


@pytest.mark.django_db
class TestFuncionariosSecretaria:
    def test_so_a_direccao_acede(self, cenario):
        for quem in ('director', 'dap'):
            assert cenario[quem].get(URL).status_code == 200
        for quem in ('chefe', 'secretaria', 'professor'):
            assert cenario[quem].get(URL).status_code == 403
            assert cenario[quem].post(URL, {'nome': 'Fulano de Tal', 'funcao': 'Administrativo', **FICHA}, format='json').status_code == 403

    def test_regista_com_codigo_e_senha_inicial(self, cenario):
        r = cenario['dap'].post(URL, {'nome': 'Ana Maria Cossa', 'funcao': 'Administrativo', 'telefone': '841234567', **FICHA}, format='json')
        assert r.status_code == 201
        u = Usuario.objects.get(id=r.data['data']['id'])
        assert u.role == 'SECRETARIA' and u.escola_id == cenario['a'].id and u.funcao == 'Administrativo'
        assert u.codigo_acesso and u.codigo_acesso.startswith('SECR')
        assert u.check_password(u.codigo_acesso)

    def test_chefe_unico_e_sincroniza_nome_na_escola(self, cenario):
        assert cenario['director'].post(URL, {'nome': 'Rosa Langa', 'funcao': 'Chefe da Secretaria', **FICHA}, format='json').status_code == 400  # a conta chefe do cenário já está activa
        Usuario.objects.filter(email='chefe.fs@sige.mz').update(ativo=False)
        r = cenario['director'].post(URL, {'nome': 'Rosa Langa', 'funcao': 'Chefe da Secretaria', **FICHA}, format='json')
        assert r.status_code == 201 and r.data['data']['role'] == 'CHEFE_SECRETARIA'
        cenario['a'].refresh_from_db()
        assert cenario['a'].chefe_secretaria_nome == 'Rosa Langa'
        r2 = cenario['director'].post(URL, {'nome': 'Outra Pessoa', 'funcao': 'Chefe da Secretaria', **FICHA}, format='json')
        assert r2.status_code == 400

    def test_varios_funcionarios_e_lista_so_da_escola(self, cenario):
        for n in ('Pedro Mondlane', 'Lina Sitoe'):
            assert cenario['director'].post(URL, {'nome': n, 'funcao': 'Administrativo', **FICHA}, format='json').status_code == 201
        cenario['dir_b'].post(URL, {'nome': 'Funcionario Escola B', 'funcao': 'Arquivista', **FICHA}, format='json')
        nomes = {x['nome'] for x in cenario['director'].get(URL).data['data']}
        assert {'Pedro Mondlane', 'Lina Sitoe'} <= nomes and 'Funcionario Escola B' not in nomes

    def test_editar_desactivar_e_isolamento(self, cenario):
        uid = cenario['director'].post(URL, {'nome': 'Carlos Tembe', 'funcao': 'Escriturário', **FICHA}, format='json').data['data']['id']
        r = cenario['director'].patch(f'{URL}/{uid}', {'nome': 'Carlos Tembe Jr', 'funcao': 'Arquivista', **FICHA}, format='json')
        assert r.status_code == 200 and r.data['data']['funcao'] == 'Arquivista'
        assert cenario['director'].patch(f'{URL}/{uid}', {'ativo': False}, format='json').data['data']['ativo'] is False
        assert cenario['dir_b'].patch(f'{URL}/{uid}', {'ativo': True}, format='json').status_code == 404

    def test_validacoes(self, cenario):
        assert cenario['director'].post(URL, {'nome': 'Ab', 'funcao': 'Administrativo', **FICHA}, format='json').status_code == 400
        assert cenario['director'].post(URL, {'nome': 'Nome Valido', 'funcao': '', **FICHA}, format='json').status_code == 400
        assert cenario['director'].post(URL, {'nome': 'Nome Valido', 'funcao': 'X', 'telefone': '84abc', **FICHA}, format='json').status_code == 400

    def test_ficha_pessoal_completa_e_foto_opcional(self, cenario):
        foto = 'data:image/jpeg;base64,/9j/4AAQSkZJRg=='
        r = cenario['director'].post(URL, {'nome': 'Maria Tivane', 'funcao': 'Arquivista', **FICHA, 'deficiencia': 'DV', 'foto_base64': foto}, format='json')
        assert r.status_code == 201
        d = r.data['data']
        assert d['genero'] == 'F' and d['data_nascimento'] == '1990-05-12' and d['nome_mae'] == 'Mae Teste' and d['deficiencia'] == 'DV' and d['tem_foto'] is True
        assert 'foto_base64' not in d
        assert cenario['director'].get(f"{URL}/{d['id']}").data['data']['foto_base64'] == foto
        # sem fotografia continua válido; editar sem enviar a foto não a apaga
        sem = cenario['director'].post(URL, {'nome': 'Sem Foto Teste', 'funcao': 'Arquivista', **FICHA}, format='json')
        assert sem.status_code == 201 and sem.data['data']['tem_foto'] is False
        cenario['director'].patch(f"{URL}/{d['id']}", {'nome': 'Maria Tivane', 'funcao': 'Arquivista', **FICHA}, format='json')
        assert cenario['director'].get(f"{URL}/{d['id']}").data['data']['tem_foto'] is True

    def test_ficha_validacoes(self, cenario):
        base = {'nome': 'Pessoa Valida', 'funcao': 'Arquivista', **FICHA}
        for alteracao in ({'genero': 'X'}, {'data_nascimento': '2999-01-01'}, {'data_nascimento': 'abc'}, {'nuit': '12345'},
                          {'nuit': '12345678a'}, {'deficiencia': 'ZZ'}, {'foto_base64': 'data:text/html;base64,AAAA'},
                          {'naturalidade': ''}, {'categoria': ''}, {'nome_mae': ''}):
            assert cenario['director'].post(URL, {**base, **alteracao}, format='json').status_code == 400, alteracao