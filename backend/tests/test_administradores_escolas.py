"""Super Admin: gestão dos Administradores das instituições (cadastro, edição, eliminação)."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola

URL = '/api/v1/saas-admin/administradores'


@pytest.fixture
def cenario(db):
    a = Escola.objects.create(nome='Escola A Adm', nif_cnpj='NUIT_ADM_A', email='a@sige.mz', status='ATIVA')
    b = Escola.objects.create(nome='Escola B Adm', nif_cnpj='NUIT_ADM_B', email='b@sige.mz', status='ATIVA')

    def cliente(role, escola, email, nome=None):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=nome or role, escola=escola)
        c = APIClient()
        c.force_authenticate(u)
        return c, u

    sa_c, _ = cliente('SUPERADMIN', None, 'sa.adm@sige.mz', 'Super')
    adm_c, adm_u = cliente('ADMIN_ESCOLA', a, 'adm.a@sige.mz', 'Admin A')
    _, adm_b = cliente('ADMIN_ESCOLA', b, 'adm.b@sige.mz', 'Admin B')
    return {'a': a, 'b': b, 'super': sa_c, 'adm': adm_c, 'adm_u': adm_u, 'adm_b': adm_b}


@pytest.mark.django_db
class TestAdministradores:
    def test_so_super_admin(self, cenario):
        assert cenario['super'].get(URL).status_code == 200
        assert cenario['adm'].get(URL).status_code == 403
        assert cenario['adm'].post(URL, {'nome': 'Intruso Qualquer', 'escola_id': str(cenario['a'].id)}, format='json').status_code == 403

    def test_lista_filtra_por_escola(self, cenario):
        r = cenario['super'].get(URL)
        assert r.data['total'] == 2
        r = cenario['super'].get(f"{URL}?escola_id={cenario['a'].id}")
        assert [d['nome'] for d in r.data['data']] == ['Admin A']

    def test_regista_com_codigo_senha_inicial_e_nome_na_escola(self, cenario):
        r = cenario['super'].post(URL, {'nome': 'Maria Chissano', 'telefone': '841234567', 'escola_id': str(cenario['a'].id)}, format='json')
        assert r.status_code == 201
        u = Usuario.objects.get(id=r.data['data']['id'])
        assert u.role == 'ADMIN_ESCOLA' and u.escola_id == cenario['a'].id
        from common.utils.senha_inicial import senha_inicial_efectiva
        assert u.codigo_acesso and u.check_password(senha_inicial_efectiva(u)) and not u.check_password('841234567')   # aleatória, não o telefone
        assert cenario['super'].post(URL, {'nome': 'Sem Escola'}, format='json').status_code == 400

    def test_edita_e_sincroniza_nome_do_director(self, cenario):
        uid = cenario['adm_u'].id
        r = cenario['super'].patch(f'{URL}/{uid}', {'nome': 'Nome Novo Admin', 'telefone': '842222222'}, format='json')
        assert r.status_code == 200
        cenario['a'].refresh_from_db()
        assert cenario['a'].director_nome == 'Nome Novo Admin'

    def test_ultimo_administrador_nao_se_elimina_nem_desactiva(self, cenario):
        uid = cenario['adm_u'].id
        assert cenario['super'].delete(f'{URL}/{uid}').status_code == 400
        assert cenario['super'].patch(f'{URL}/{uid}', {'ativo': False}, format='json').status_code == 400
        assert Usuario.objects.filter(id=uid).exists()

    def test_elimina_quando_ha_outro(self, cenario):
        r = cenario['super'].post(URL, {'nome': 'Segundo Admin', 'escola_id': str(cenario['a'].id)}, format='json')
        novo = r.data['data']['id']
        assert cenario['super'].patch(f'{URL}/{novo}', {'ativo': False}, format='json').status_code == 200
        assert cenario['super'].patch(f'{URL}/{novo}', {'ativo': True}, format='json').status_code == 200
        assert cenario['super'].delete(f'{URL}/{novo}').status_code == 200
        assert not Usuario.objects.filter(id=novo).exists()
        assert Usuario.objects.filter(id=cenario['adm_u'].id).exists()
        assert cenario['super'].delete(f"{URL}/{cenario['adm_b'].id}").status_code == 400  # único da escola B

    def test_contacto_da_instituicao_nao_passa_para_os_directores(self, db):
        from apps.tenants.models import Plano
        Plano.objects.create(nome='MENSAL', preco=1500, duracao_dias=30)
        sa = Usuario.objects.create_user(email='sa.cont@sige.mz', password='SchoolPass2026!', role='SUPERADMIN', nome='Super')
        c = APIClient()
        c.force_authenticate(sa)
        base = {'nome': 'Escola Contactos', 'nif_cnpj': '400999111', 'email': 'inst@sige.edu.mz', 'telefone': '+258 21 000 000',
                'provincia': 'Gaza', 'distrito': 'Chibuto'}
        r = c.post('/api/v1/saas-admin/escolas', {**base, 'adminTelefone': '841111111', 'secretariaTelefone': '842222222'}, format='json')
        assert r.status_code == 201, r.content
        e = Escola.objects.get(nif_cnpj='400999111')
        assert e.telefone == '+258 21 000 000'
        assert Usuario.objects.get(escola=e, role='ADMIN_ESCOLA').telefone == '841111111'
        assert Usuario.objects.get(escola=e, role='CHEFE_SECRETARIA').telefone == '842222222'
        assert (Usuario.objects.get(escola=e, role='DAP').telefone or '') == ''   # sem contacto próprio: nunca o da instituição
        # sem telefone do director: a conta fica sem contacto, não herda o da instituição
        r = c.post('/api/v1/saas-admin/escolas', {**base, 'nome': 'Escola Sem Contacto', 'nif_cnpj': '400999222', 'email': 'i2@sige.edu.mz'}, format='json')
        assert r.status_code == 201, r.content
        e2 = Escola.objects.get(nif_cnpj='400999222')
        assert (Usuario.objects.get(escola=e2, role='ADMIN_ESCOLA').telefone or '') == ''

    def test_nao_toca_noutros_perfis(self, cenario):
        prof = Usuario.objects.create_user(email='prof.adm@sige.mz', password='SchoolPass2026!', role='PROFESSOR', nome='Prof', escola=cenario['a'])
        assert cenario['super'].delete(f'{URL}/{prof.id}').status_code == 404
