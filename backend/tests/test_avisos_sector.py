"""«Notificar»: o aviso chega só ao sector que resolve, na própria escola, e fecha quando é atendido."""
from apps.tenants.models import AvisoSector
from tests.test_contas_pagamento_escola import _cliente, _escola, _portal

URL = '/api/v1/avisos-sector/'


def test_professor_notifica_e_so_o_sector_certo_da_mesma_escola_ve(db):
    a, b = _escola(11), _escola(12)
    professor = _cliente('PROFESSOR', a, 'prof@sige.mz')
    dap, dap_b = _cliente('DAP', a, 'dap@sige.mz'), _cliente('DAP', b, 'dapb@sige.mz')
    direccao, secretaria = _cliente('DIRECTOR_ESCOLA', a, 'dir@sige.mz'), _cliente('SECRETARIA', a, 'sec@sige.mz')

    res = professor.post(URL, {'assunto': 'turmas'}, format='json')
    assert res.status_code == 201 and 'Sector Pedagógico' in res.data['message']
    assert 'Já notificou' in professor.post(URL, {'assunto': 'turmas'}, format='json').data['message']
    assert AvisoSector.objects.count() == 2   # Sector Pedagógico e Direcção, sem repetir

    avisos = dap.get(URL).data['data']
    assert [x['titulo'] for x in avisos] == ['Falta o cadastro das Turmas'] and avisos[0]['pagina'] == 'turmas'
    assert dap_b.get(URL).data['data'] == [] and secretaria.get(URL).data['data'] == []
    assert professor.get(URL).data['data'] == []
    assert dap_b.post(f'{URL}{avisos[0]["id"]}/atendido/').status_code == 404
    assert secretaria.post(f'{URL}{avisos[0]["id"]}/atendido/').status_code == 404

    assert dap.post(f'{URL}{avisos[0]["id"]}/atendido/').status_code == 200
    assert dap.get(URL).data['data'] == [] and direccao.get(URL).data['data'] == []


def test_portal_so_notifica_as_contas_e_a_etapa_de_configuracao_vai_a_quem_resolve(db):
    a = _escola(13)
    aluno, _ = _portal(a, 13)
    assert aluno.post(URL, {'assunto': 'turmas'}, format='json').status_code == 400
    assert aluno.post(URL, {'assunto': 'contas_pagamento'}, format='json').status_code == 201
    financas = _cliente('FINANCEIRO', a, 'fin13@sige.mz')
    assert financas.get(URL).data['data'][0]['titulo'] == 'Falta o cadastro das contas de pagamento'
    assert financas.post(URL, {'assunto': 'contas_pagamento'}, format='json').status_code == 201   # também avisa a Direcção
    assert financas.post(URL, {'assunto': 'inventado'}, format='json').status_code == 400

    secretaria = _cliente('SECRETARIA', a, 'sec13@sige.mz')
    assert secretaria.post(URL, {'assunto': 'prontidao:turmas'}, format='json').status_code in (201, 400)
    etapas = _cliente('DIRECTOR_ESCOLA', a, 'dir13@sige.mz').get('/api/v1/escola-admin/prontidao/').data['data']['sectores']
    pendente = next(i for s in etapas if s['id'] == 'pedagogico' for i in s['itens'] if i['estado'] != 'OK' and 'secretaria' not in i['quem'])
    res = secretaria.post(URL, {'assunto': f'prontidao:{pendente["id"]}'}, format='json')
    assert res.status_code == 201, res.data
    assert AvisoSector.objects.filter(assunto=f'prontidao:{pendente["id"]}', sector=pendente['quem'][0]).exists()
