import pytest
from rest_framework.test import APIClient
from apps.accounts.models import Usuario
from apps.tenants import categorias
from apps.tenants.models import Escola, Plano


def _valida(cat, regime='CLASSES', classes=None, daps=None):
    return categorias.validar_configuracao(cat, regime, classes, daps or [])


class TestValidacao:
    def test_quatro_categorias_e_classes_permitidas(self):
        cats = {c['codigo']: c['classes'] for c in categorias.catalogo()}
        assert cats['PRIMARIO'] == [f'{n}ª Classe' for n in range(1, 7)]
        assert cats['BASICO_1CICLO'] == ['7ª Classe', '8ª Classe', '9ª Classe']
        assert cats['SEC_2CICLO'] == ['10ª Classe', '11ª Classe', '12ª Classe']
        assert len(cats['SEC_1E2CICLO']) == 6

    def test_classe_fora_da_categoria_e_recusada(self):
        _, erro = _valida('PRIMARIO', classes=['1ª Classe', '8ª Classe'])
        assert erro and '8.ª' in erro

    def test_niveis_nao_tem_classes(self):
        dados, erro = _valida('SEC_2CICLO', regime='NIVEIS', classes=['10ª Classe'])
        assert not erro and dados['classes_autorizadas'] == []

    def test_sem_classes_em_regime_classes_e_recusado(self):
        assert _valida('SEC_2CICLO', classes=[])[1]

    def test_so_o_1e2_ciclos_admite_dois_directores(self):
        daps = [{'ciclo': 1, 'nome': 'A'}, {'ciclo': 2, 'nome': 'B'}]
        dados, erro = _valida('SEC_2CICLO', classes=['10ª Classe'], daps=daps)
        assert not erro and len(dados['directores_pedagogicos']) == 1
        dados, erro = _valida('SEC_1E2CICLO', classes=['7ª Classe', '10ª Classe'], daps=daps)
        assert not erro and [d['ciclo'] for d in dados['directores_pedagogicos']] == [1, 2]

    def test_mais_de_dois_ou_ciclo_repetido_e_recusado(self):
        cls = ['7ª Classe', '10ª Classe']
        assert _valida('SEC_1E2CICLO', classes=cls, daps=[{'ciclo': 1, 'nome': 'A'}] * 3)[1]
        assert _valida('SEC_1E2CICLO', classes=cls, daps=[{'ciclo': 1, 'nome': 'A'}, {'ciclo': 1, 'nome': 'B'}])[1]

    def test_director_so_coordena_classes_do_seu_ciclo(self):
        cls = ['7ª Classe', '8ª Classe', '10ª Classe']
        daps = [{'ciclo': 1, 'nome': 'A', 'classes': ['10ª Classe']}]
        assert _valida('SEC_1E2CICLO', classes=cls, daps=daps)[1]
        daps = [{'ciclo': 1, 'nome': 'A', 'classes': ['7ª Classe']}, {'ciclo': 2, 'nome': 'B', 'classes': ['7ª Classe']}]
        assert _valida('SEC_1E2CICLO', classes=cls, daps=daps)[1]

    def test_director_sem_escolha_coordena_as_classes_autorizadas_do_ciclo(self):
        dados, _ = _valida('SEC_1E2CICLO', classes=['7ª Classe', '9ª Classe', '11ª Classe'],
                           daps=[{'ciclo': 1, 'nome': 'A'}, {'ciclo': 2, 'nome': 'B'}])
        d1, d2 = dados['directores_pedagogicos']
        assert d1['classes'] == ['7ª Classe', '9ª Classe'] and d2['classes'] == ['11ª Classe']


@pytest.mark.django_db
class TestApiSuperAdmin:
    def setup_method(self):
        self.client = APIClient()
        Usuario.objects.create_user(email='root.cat@sige.co.mz', password='SuperPassword123!', role='SUPERADMIN')
        Plano.objects.create(nome='MENSAL', preco=1500, duracao_dias=30)
        self._login('root.cat@sige.co.mz', 'SuperPassword123!')

    def _login(self, email, senha):
        res = self.client.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
        assert res.status_code == 200
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")

    def _criar(self, **extra):
        corpo = {'nome': 'Escola Categoria', 'nif_cnpj': '400111222', 'email': 'cat@sige.edu.mz',
                 'provincia': 'Gaza', 'distrito': 'Chibuto', **extra}
        return self.client.post('/api/v1/saas-admin/escolas', corpo, format='json')

    def test_cria_escola_1e2_ciclos_com_dois_directores_pedagogicos(self):
        res = self._criar(categoria_escola='SEC_1E2CICLO', regime_curricular='CLASSES',
                          classes_autorizadas=['8ª Classe', '9ª Classe', '10ª Classe', '12ª Classe'],
                          directores_pedagogicos=[
                              {'ciclo': 1, 'nome': 'Director Um', 'classes': ['8ª Classe', '9ª Classe']},
                              {'ciclo': 2, 'nome': 'Director Dois', 'classes': ['10ª Classe', '12ª Classe']}])
        assert res.status_code == 201, res.content
        e = Escola.objects.get(nif_cnpj='400111222')
        assert e.categoria_escola == 'SEC_1E2CICLO' and e.tipo_escola == 'S'
        assert set(e.config_classes_exames) == {'8ª Classe', '9ª Classe', '10ª Classe', '12ª Classe'}
        daps = Usuario.objects.filter(escola=e, role='DAP')
        assert daps.count() == 2
        assert {d['nome'] for d in e.directores_pedagogicos} == {'Director Um', 'Director Dois'}
        assert len({u.codigo_acesso for u in daps}) == 2

    def test_categoria_primaria_recusa_classe_secundaria(self):
        res = self._criar(categoria_escola='PRIMARIO', classes_autorizadas=['1ª Classe', '10ª Classe'])
        assert res.status_code == 400
        assert not Escola.objects.filter(nif_cnpj='400111222').exists()

    def test_escola_de_niveis_nao_tem_classes(self):
        res = self._criar(categoria_escola='PRIMARIO', regime_curricular='NIVEIS')
        assert res.status_code == 201, res.content
        e = Escola.objects.get(nif_cnpj='400111222')
        assert e.regime_curricular == 'NIVEIS' and e.classes_autorizadas == [] and e.tipo_escola == 'P'

    def test_clientes_antigos_sem_categoria_continuam_a_funcionar(self):
        res = self._criar(tipo_escola='B')
        assert res.status_code == 201, res.content
        e = Escola.objects.get(nif_cnpj='400111222')
        assert e.categoria_escola == 'BASICO_1CICLO' and e.classes_autorizadas == []

    def test_escola_nao_adiciona_classe_nao_autorizada_nem_muda_regime(self):
        res = self._criar(categoria_escola='BASICO_1CICLO', classes_autorizadas=['7ª Classe', '8ª Classe'])
        assert res.status_code == 201, res.content
        e = Escola.objects.get(nif_cnpj='400111222')
        admin = Usuario.objects.filter(escola=e, role='ADMIN_ESCOLA').first()
        admin.set_password('AdminCat123!')
        admin.save()
        self._login(admin.email, 'AdminCat123!')
        r = self.client.put('/api/v1/escola-admin/classes-exames', {'nome': '12ª Classe'}, format='json')
        assert r.status_code == 403, r.content
        self.client.put('/api/v1/escola-admin/classes-exames', {'regime': 'NIVEIS'}, format='json')
        e.refresh_from_db()
        assert e.regime_curricular == 'CLASSES'
