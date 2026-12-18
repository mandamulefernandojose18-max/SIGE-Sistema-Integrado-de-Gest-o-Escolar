"""Cadastro de professores com a ficha pessoal completa (mesma lógica dos funcionários da Secretaria)."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola

URL = '/api/v1/professores/'
FOTO = 'data:image/png;base64,iVBORw0KGgo='
BASE = {
    'nome': 'Joao', 'apelido': 'Mabunda', 'genero': 'M', 'email': 'joao.mabunda.ficha@sige.mz', 'telefone': '841111111',
    'data_nascimento': '1985-03-02', 'naturalidade_provincia': 'Gaza', 'naturalidade': 'Chibuto', 'tipo_documento': 'Certidão de Nascimento', 'numero_documento': 'CN 998877', 'nome_pai': 'Pai Teste', 'nome_mae': 'Mae Teste',
    'carreira': 'DN1', 'area_formacao': 'Matematica', 'especialidade': 'Matematica', 'nuit': '123456789', 'deficiencia': '',
}


@pytest.fixture(autouse=True)
def _foto_de_teste_aceite(monkeypatch):
    monkeypatch.setattr('common.utils.foto_meio_corpo.verificar_foto', lambda foto: None)


@pytest.fixture
def cenario(db):
    escola = Escola.objects.create(nome='Escola Ficha Teste', nif_cnpj='NUIT_PF_A', email='pf@sige.mz', status='ATIVA')

    def cliente(role, email):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=role, escola=escola)
        c = APIClient()
        c.force_authenticate(u)
        return c

    return {'secretaria': cliente('SECRETARIA', 'secr.pf@sige.mz'), 'professor': cliente('PROFESSOR', 'prof.pf@sige.mz')}


@pytest.mark.django_db
class TestProfessoresFicha:
    def test_secretaria_regista_com_ficha_e_foto(self, cenario):
        r = cenario['secretaria'].post(URL, {**BASE, 'foto_base64': FOTO}, format='json')
        assert r.status_code == 201, r.data
        d = r.data['data']
        assert d['naturalidade'] == 'Chibuto' and d['naturalidade_provincia'] == 'Gaza' and d['tipo_documento'] == 'Certidão de Nascimento' and d['nome_mae'] == 'Mae Teste' and d['area_formacao'] == 'Matematica'
        assert d['tem_foto'] is True and 'foto_base64' not in d
        assert cenario['secretaria'].get(f"{URL}{d['id']}/foto/").data['data']['foto_base64'] == FOTO

    def test_foto_e_opcional_e_validacoes(self, cenario):
        assert cenario['secretaria'].post(URL, {**BASE, 'email': 'sem.foto@sige.mz'}, format='json').status_code == 201
        for alteracao in ({'foto_base64': 'data:text/html;base64,AAAA'}, {'deficiencia': 'ZZ'}, {'naturalidade': 'Lichinga'}, {'tipo_documento': 'Outro Papel'}, {'data_nascimento': '2999-01-01'}):
            r = cenario['secretaria'].post(URL, {**BASE, 'email': 'inv@sige.mz', **alteracao}, format='json')
            assert r.status_code == 400, alteracao

    def test_desactivar_professor_bloqueia_a_conta(self, cenario):
        pid = cenario['secretaria'].post(URL, {**BASE, 'email': 'bloq@sige.mz'}, format='json').data['data']['id']
        conta = Usuario.objects.get(professor_id=pid)
        assert conta.ativo
        assert cenario['secretaria'].patch(f'{URL}{pid}/', {'ativo': False}, format='json').status_code == 200
        conta.refresh_from_db()
        assert conta.ativo is False
        cenario['secretaria'].patch(f'{URL}{pid}/', {'ativo': True}, format='json')
        conta.refresh_from_db()
        assert conta.ativo is True

    def test_professor_nao_regista(self, cenario):
        assert cenario['professor'].post(URL, BASE, format='json').status_code == 403
