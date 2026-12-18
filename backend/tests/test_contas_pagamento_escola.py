"""Contas de pagamento: cada escola define as suas; as do Super Admin só servem as assinaturas."""
from django.utils import timezone
from rest_framework.test import APIClient

from apps.pagamentos.models import ContasPagamentoEscola
from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.pagamentos.models import Pagamento
from apps.tenants.models import Escola, Plano, SaasCoordenadasPagamento

URL = '/api/v1/pagamentos/contas-escola/'
CONTAS = {'numerario_aceita': True, 'numerario_local': 'Secretaria', 'mpesa_numero': '+258 84 000 0001', 'mpesa_titular': 'Titular de teste',
          'bancos': [{'banco': 'BCI', 'conta': '123', 'titular': 'Titular de teste'}]}


def _cliente(role, escola, email, **extra):
    cliente = APIClient()
    cliente.force_authenticate(Usuario.objects.create_user(email=email, password='PassX123!', role=role, escola=escola, **extra))
    return cliente


def _escola(n):
    plano = Plano.objects.create(nome=f'PLANO_CONTAS_{n}', preco=1000, duracao_dias=30)
    return Escola.objects.create(nome=f'Escola {n}', nif_cnpj=f'40000000{n}', email=f'c{n}@sige.mz',
                                 status='ATIVA', plano=plano)


def _portal(escola, n):
    aluno = Aluno.objects.create(escola=escola, matricula=f'C{n}', nome='Aluno', apelido='Teste',
                                 data_nascimento='2010-01-01', genero='M')
    cliente = _cliente('ALUNO', escola, f'aluno{n}@sige.mz', aluno_id=aluno.id, codigo_acesso=f'ALU-{n}')
    pag = Pagamento.objects.create(escola=escola, aluno=aluno, descricao='Propina', mes_referencia='2026-02',
                                   valor=100, data_vencimento=timezone.now())
    return cliente, pag


def test_cada_escola_define_as_suas_e_as_do_super_admin_nao_entram(db):
    saas = SaasCoordenadasPagamento.get_singleton()
    saas.mpesa_numero, saas.mpesa_titular = '849999999', 'Plataforma'
    saas.save()
    a, b = _escola(1), _escola(2)
    director = _cliente('ADMIN_ESCOLA', a, 'dir1@sige.mz')
    assert director.get(URL).data['data']['mpesa_numero'] == ''          # nada é preenchido sozinho
    aluno_a, _ = _portal(a, 1)
    aluno_b, _ = _portal(b, 2)
    assert aluno_a.get('/api/v1/alunos/me/pagamentos').json()['contas_escola']['mpesa_numero'] == ''

    res = director.put(URL, CONTAS, format='json')
    assert res.status_code == 200, res.data
    assert aluno_a.get('/api/v1/alunos/me/pagamentos').json()['contas_escola']['mpesa_numero'] == '840000001'
    assert aluno_b.get('/api/v1/alunos/me/pagamentos').json()['contas_escola'] == {
        'numerario_aceita': False, 'numerario_local': '', 'pos_aceita': False, 'mpesa_numero': '', 'mpesa_titular': '',
        'emola_numero': '', 'emola_titular': '', 'bancos': []}
    for cliente in (aluno_a, _cliente('PROFESSOR', a, 'prof1@sige.mz')):
        assert cliente.get('/api/v1/saas/coordenadas/').status_code == 403
        assert cliente.put(URL, CONTAS, format='json').status_code == 403


def test_validacao_e_carteiras_registadas(db):
    a = _escola(3)
    financas = _cliente('FINANCEIRO', a, 'fin3@sige.mz')
    for mau in ({'mpesa_numero': '861234567', 'mpesa_titular': 'T'}, {'mpesa_numero': '841234567'},
                {'bancos': [{'banco': 'BCI', 'titular': 'T'}]}, {'bancos': [{'banco': 'BCI', 'nib': '123', 'titular': 'T'}]}):
        res = financas.put(URL, mau, format='json')
        assert res.status_code == 400 and res.data['message'], mau
    assert _cliente('SECRETARIA', a, 'sec3@sige.mz').put(URL, CONTAS, format='json').status_code == 403
    assert financas.put(URL, CONTAS, format='json').status_code == 200
    aluno, pag = _portal(a, 3)
    corpo = {'pagamento_id': str(pag.id), 'referencia': 'REF1', 'telefone': '861234567'}
    assert aluno.post('/api/v1/alunos/me/pagamentos/', {**corpo, 'metodo_pagamento': 'EMOLA'}, format='json').status_code == 400
    assert aluno.post('/api/v1/alunos/me/pagamentos/', {**corpo, 'metodo_pagamento': 'MPESA'}, format='json').status_code == 200


def test_so_se_liquida_com_forma_configurada(db):
    a = _escola(4)
    financas = _cliente('FINANCEIRO', a, 'fin4@sige.mz')
    aluno, pag = _portal(a, 4)
    url = f'/api/v1/pagamentos/{pag.id}/liquidar/'
    res = financas.post(url, {'metodo_pagamento': 'NUMERARIO'}, format='json')
    assert res.status_code == 400 and 'Contas de Pagamento' in res.data['message']
    assert financas.get(URL).data['data']['formas'] == []
    assert aluno.post('/api/v1/alunos/me/pagamentos/', {'pagamento_id': str(pag.id), 'referencia': 'R', 'metodo_pagamento': 'MPESA'},
                      format='json').status_code == 400
    assert financas.put(URL, {'numerario_aceita': True}, format='json').status_code == 200
    assert financas.get(URL).data['data']['formas'] == ['NUMERARIO']
    assert financas.post(url, {'metodo_pagamento': 'MPESA'}, format='json').status_code == 400
    assert financas.post(url, {'metodo_pagamento': 'NUMERARIO'}, format='json').status_code == 200


def test_emola_aceita_88_e_as_contas_actualizam_o_mesmo_registo(db):
    a = _escola(5)
    financas = _cliente('FINANCEIRO', a, 'fin5@sige.mz')
    r = financas.put(URL, {'emola_numero': '880000000', 'emola_titular': 'Teste'}, format='json')
    assert r.status_code == 200 and r.data['data']['emola_numero'] == '880000000'
    r = financas.put(URL, {'emola_numero': '+258 86 000 0001', 'emola_titular': 'Outro Titular'}, format='json')
    assert r.status_code == 200
    assert financas.get(URL).data['data']['emola_titular'] == 'Outro Titular'
    assert ContasPagamentoEscola.objects.filter(escola=a).count() == 1
    r = financas.put(URL, {'emola_numero': '890000000', 'emola_titular': 'Teste'}, format='json')
    assert r.status_code == 400 and '86, 87 ou 88' in r.data['message']
    from apps.ferramentas.views import normalizar_telefone_mz
    assert normalizar_telefone_mz('880000000')[1] == 'MOVITEL'


def test_paginas_e_version_json_declaram_o_mesmo_build():
    import json
    import re
    from pathlib import Path
    frontend = Path(__file__).resolve().parents[2] / 'frontend'
    build = json.loads((frontend / 'version.json').read_text(encoding='utf-8'))['build']
    for pagina in ('index.html', 'login.html', 'painel.html'):
        texto = (frontend / pagina).read_text(encoding='utf-8')
        assert re.search(r'name="sige-build" content="([0-9_]+)"', texto).group(1) == build, pagina
