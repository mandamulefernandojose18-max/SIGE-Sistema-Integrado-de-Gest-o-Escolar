"""Excel das listas dos painéis: Super Admin sem escola exporta; Aluno e Encarregado continuam só com PDF."""
import io
import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano

URL = '/api/v1/impressao/exportar-tabela/xlsx/'
CORPO = {'titulo': 'Relatório SaaS', 'cabecalhos': ['Instituição', 'Estado'], 'linhas': [['Escola X', 'ACTIVA']]}
SENHA = 'Excel123!pass'


def _cliente(email):
    c = APIClient()
    r = c.post('/api/v1/auth/login/', {'email': email, 'password': SENHA}, format='json')
    assert r.status_code == 200, r.data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")
    return c


@pytest.fixture
def escola(db):
    plano = Plano.objects.create(nome='PLANO_XLSX', preco=1500, duracao_dias=30)
    return Escola.objects.create(nome='Escola Excel Real', nif_cnpj='55443322', email='x@escola.mz',
                                 status='ATIVA', plano=plano)


def test_superadmin_sem_escola_exporta_excel_com_nome_do_sige(escola):
    Usuario.objects.create_user(email='sa.excel@sige.mz', password=SENHA, role='SUPERADMIN')
    res = _cliente('sa.excel@sige.mz').post(URL, CORPO, format='json')
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    textos = ' '.join(str(c.value) for row in wb.active.iter_rows() for c in row if c.value is not None).upper()
    assert 'SIGEIMA' in textos and 'ESCOLA X' in textos
    assert 'ESCOLA EXCEL REAL' not in textos  # nunca o nome de uma instituição que ele não escolheu


def test_superadmin_com_escola_usa_o_nome_dessa_escola(escola):
    Usuario.objects.create_user(email='sa2.excel@sige.mz', password=SENHA, role='SUPERADMIN')
    res = _cliente('sa2.excel@sige.mz').post(URL, CORPO, format='json', HTTP_X_TENANT_ID=str(escola.id))
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert 'ESCOLA EXCEL REAL' in ' '.join(str(c.value) for row in wb.active.iter_rows() for c in row if c.value).upper()


@pytest.mark.parametrize('papel', ['ALUNO', 'ENCARREGADO'])
def test_aluno_e_encarregado_continuam_sem_excel(escola, papel):
    Usuario.objects.create_user(email=f'{papel.lower()}.excel@escola.mz', password=SENHA, role=papel, escola=escola)
    res = _cliente(f'{papel.lower()}.excel@escola.mz').post(URL, CORPO, format='json')
    assert res.status_code == 403
