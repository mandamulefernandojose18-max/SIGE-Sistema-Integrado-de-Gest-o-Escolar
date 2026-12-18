"""Direcção da Escola: editar o director e adicionar outros membros (adjunto, pedagógico, chefe da secretaria)."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola

URL = '/api/v1/escola-admin/direccao'


@pytest.fixture
def cenario(db):
    a = Escola.objects.create(nome='Escola A Dir', nif_cnpj='NUIT_DIR_A', email='a@sige.mz', status='ATIVA')
    b = Escola.objects.create(nome='Escola B Dir', nif_cnpj='NUIT_DIR_B', email='b@sige.mz', status='ATIVA')

    def cliente(role, escola, email, nome=None):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=nome or role, escola=escola)
        c = APIClient()
        c.force_authenticate(u)
        return c, u

    admin_c, admin_u = cliente('ADMIN_ESCOLA', a, 'adm.dir@sige.mz', 'Director Titular')
    prof_c, _ = cliente('PROFESSOR', a, 'prof.dir@sige.mz')
    dir_b_c, dir_b_u = cliente('ADMIN_ESCOLA', b, 'adm.b.dir@sige.mz')
    return {'a': a, 'admin': admin_c, 'admin_u': admin_u, 'professor': prof_c, 'dir_b': dir_b_c, 'dir_b_u': dir_b_u}


@pytest.mark.django_db
class TestDireccaoEscola:
    def test_so_a_direccao_acede(self, cenario):
        assert cenario['admin'].get(URL).status_code == 200
        assert cenario['professor'].get(URL).status_code == 403

    def test_edita_director_e_sincroniza_nome(self, cenario):
        uid = cenario['admin_u'].id
        r = cenario['admin'].patch(f'{URL}/{uid}', {'nome': 'Novo Nome Director', 'telefone': '841111111'}, format='json')
        assert r.status_code == 200 and r.data['data']['titular'] is True
        cenario['a'].refresh_from_db()
        assert cenario['a'].director_nome == 'Novo Nome Director'
        assert Usuario.objects.get(id=uid).role == 'ADMIN_ESCOLA'

    def test_director_cadastra_so_pedagogico_e_chefe(self, cenario):
        assert cenario['admin'].post(URL, {'nome': 'Joana Adjunta', 'cargo': 'DIRECTOR_ADJUNTO'}, format='json').status_code == 400
        r = cenario['admin'].post(URL, {'nome': 'Paulo Pedagogo', 'cargo': 'PEDAGOGICO', 'telefone': '842222222'}, format='json')
        assert r.status_code == 201
        u = Usuario.objects.get(id=r.data['data']['id'])
        from common.utils.senha_inicial import senha_inicial_efectiva
        assert u.role == 'DAP' and u.escola_id == cenario['a'].id
        assert u.check_password(senha_inicial_efectiva(u)) and not u.check_password('842222222')   # aleatória, não o telefone
        assert [c['id'] for c in cenario['admin'].get(URL).data['cargos']] == ['PEDAGOGICO', 'CHEFE_SECRETARIA']
        r3 = cenario['admin'].post(URL, {'nome': 'Rosa Chefe', 'cargo': 'CHEFE_SECRETARIA'}, format='json')
        assert r3.status_code == 201
        cenario['a'].refresh_from_db()
        assert cenario['a'].chefe_secretaria_nome == 'Rosa Chefe'
        # Só um Chefe da Secretaria activo
        assert cenario['admin'].post(URL, {'nome': 'Outra Chefe', 'cargo': 'CHEFE_SECRETARIA'}, format='json').status_code == 400

    def test_so_o_director_escreve(self, cenario):
        dap = Usuario.objects.create_user(email='dap.dir@sige.mz', password='SchoolPass2026!', role='DAP', nome='DAP', escola=cenario['a'])
        c = APIClient()
        c.force_authenticate(dap)
        assert c.get(URL).status_code == 200
        assert c.post(URL, {'nome': 'Rosa Chefe', 'cargo': 'CHEFE_SECRETARIA'}, format='json').status_code == 403

    def test_nao_cria_segundo_director_titular(self, cenario):
        assert cenario['admin'].post(URL, {'nome': 'Falso Director', 'cargo': 'DIRECTOR'}, format='json').status_code == 400

    def test_titular_nao_se_desactiva_e_isolamento(self, cenario):
        uid = cenario['admin_u'].id
        assert cenario['admin'].patch(f'{URL}/{uid}', {'ativo': False}, format='json').status_code == 400
        # outra escola não vê nem altera
        assert cenario['dir_b'].patch(f'{URL}/{uid}', {'nome': 'Intruso Qualquer'}, format='json').status_code == 404
        ids = [d['id'] for d in cenario['dir_b'].get(URL).data['data']]
        assert str(uid) not in ids

    def test_desactiva_e_reactiva_pedagogico(self, cenario):
        r = cenario['admin'].post(URL, {'nome': 'Joana Pedagoga', 'cargo': 'PEDAGOGICO'}, format='json')
        uid = r.data['data']['id']
        assert cenario['admin'].patch(f'{URL}/{uid}', {'ativo': False}, format='json').status_code == 200
        assert Usuario.objects.get(id=uid).ativo is False
        assert cenario['admin'].patch(f'{URL}/{uid}', {'ativo': True}, format='json').status_code == 200
        assert Usuario.objects.get(id=uid).ativo is True


@pytest.mark.django_db
def test_superadmin_gere_direccao_de_qualquer_escola(cenario):
    sa = Usuario.objects.create_user(email='sa.dir@sige.mz', password='SchoolPass2026!', role='SUPERADMIN', nome='Super')
    c = APIClient()
    c.force_authenticate(sa)
    a = cenario['a']
    r = c.get(f'{URL}?escola_id={a.id}')
    assert r.status_code == 200 and [d['id'] for d in r.data['data']] == [str(cenario['admin_u'].id)]
    r = c.post(f'{URL}?escola_id={a.id}', {'nome': 'Pedagogo do Super', 'cargo': 'PEDAGOGICO'}, format='json')
    assert r.status_code == 201 and Usuario.objects.get(id=r.data['data']['id']).escola_id == a.id
    r = c.patch(f"{URL}/{cenario['admin_u'].id}?escola_id={a.id}", {'nome': 'Titular Renomeado'}, format='json')
    assert r.status_code == 200
    a.refresh_from_db()
    assert a.director_nome == 'Titular Renomeado'
    # o titular de A não é acessível indicando a escola B
    assert c.patch(f"{URL}/{cenario['admin_u'].id}?escola_id={cenario['dir_b_u'].escola_id}",
                   {'nome': 'Intruso Qualquer'}, format='json').status_code == 404


@pytest.mark.django_db
def test_fotografia_do_membro_da_direccao(cenario, monkeypatch):
    from common.utils import foto_meio_corpo
    foto = 'data:image/jpeg;base64,/9j/AAAA'
    monkeypatch.setattr(foto_meio_corpo, 'verificar_foto', lambda f: None)
    r = cenario['admin'].post(URL, {'nome': 'Paulo Pedagogo', 'cargo': 'PEDAGOGICO', 'foto_base64': foto}, format='json')
    assert r.status_code == 201, r.data
    uid = r.data['data']['id']
    assert r.data['data']['tem_foto'] is True
    assert cenario['admin'].get(f'{URL}/{uid}').data['data']['foto_base64'] == foto
    assert cenario['dir_b'].get(f'{URL}/{uid}').status_code == 404          # outra escola não vê
    # editar sem enviar a fotografia mantém-na; vazia remove-a
    cenario['admin'].patch(f'{URL}/{uid}', {'nome': 'Paulo Pedagogo'}, format='json')
    assert Usuario.objects.get(id=uid).foto_base64 == foto
    cenario['admin'].patch(f'{URL}/{uid}', {'nome': 'Paulo Pedagogo', 'foto_base64': ''}, format='json')
    assert Usuario.objects.get(id=uid).foto_base64 == ''
    # fotografia recusada (corpo inteiro) não grava nada
    monkeypatch.setattr(foto_meio_corpo, 'verificar_foto', lambda f: foto_meio_corpo.MSG_CORPO_INTEIRO)
    r = cenario['admin'].patch(f'{URL}/{uid}', {'nome': 'Outro Nome', 'foto_base64': foto}, format='json')
    assert r.status_code == 400 and Usuario.objects.get(id=uid).nome == 'Paulo Pedagogo'
