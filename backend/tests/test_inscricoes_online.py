"""Portal de auto-inscrição: prazo, validação, pagamento antes da matrícula, perfis e isolamento entre escolas."""
import datetime

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno, PedidoInscricao
from apps.pagamentos.models import ContasPagamentoEscola, Pagamento
from apps.tenants.models import Escola
from apps.turmas.models import Turma

PUB = '/api/v1/public'
ESC = '/api/v1/alunos/inscricoes-online'


@pytest.fixture
def cenario(db):
    cache.clear()                       # os limites de pedidos por origem não passam de um teste para outro
    agora = timezone.now()
    a = Escola.objects.create(nome='Escola A Teste', nif_cnpj='NUIT_IN_A', email='a.in@sige.mz', status='ATIVA',
                              distrito='Massinga', provincia='Inhambane', ano_letivo_ativo='2026',
                              config_classes_exames={'8ª Classe': False}, inscricoes_abertas=True,
                              inscricoes_inicio=agora - datetime.timedelta(days=2),
                              inscricoes_fim=agora + datetime.timedelta(days=5), inscricoes_taxa=150)
    b = Escola.objects.create(nome='Escola B Teste', nif_cnpj='NUIT_IN_B', email='b.in@sige.mz', status='ATIVA')
    ContasPagamentoEscola.objects.create(escola=a, mpesa_numero='841234567', mpesa_titular='Escola A',
                                         numerario_aceita=True)
    turma = Turma.objects.create(escola=a, nome='8A', grau_ano='8ª Classe', ano_letivo='2026', capacidade_maxima=1)

    def conta(role, escola, email):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=f'Conta {role}',
                                        escola=escola)
        c = APIClient()
        c.force_authenticate(u)
        return c

    return {'a': a, 'b': b, 'turma': turma, 'anon': APIClient(),
            'secr': conta('SECRETARIA', a, 'secr.in@sige.mz'), 'fin': conta('FINANCEIRO', a, 'fin.in@sige.mz'),
            'dir': conta('DIRECTOR_ESCOLA', a, 'dir.in@sige.mz'), 'prof': conta('PROFESSOR', a, 'prof.in@sige.mz'),
            'outra': conta('CHEFE_SECRETARIA', b, 'outra.in@sige.mz')}


def _dados(escola, **extra):
    d = {'escola': str(escola.id), 'classe': '8ª Classe', 'turno': 'MANHA', 'nome': 'Candidata', 'apelido': 'Teste',
         'genero': 'F', 'data_nascimento': '2012-05-06', 'tipo_documento': 'Bilhete de Identidade',
         'numero_documento': '110100100200A', 'nome_responsavel': 'Encarregado Teste',
         'contato_responsavel': '84 123 4567', 'forma_pagamento': 'PRESENCIAL'}
    d.update(extra)
    return d


def _inscrever(cenario, **extra):
    return cenario['anon'].post(f'{PUB}/inscrever-aluno/', _dados(cenario['a'], **extra), format='json')


@pytest.mark.django_db
def test_inscricoes_para_o_ano_seguinte(cenario):
    periodo = {'abertas': True, 'inicio': timezone.localdate().isoformat(),
               'fim': (timezone.localdate() + datetime.timedelta(days=5)).isoformat(), 'taxa': '150'}
    assert cenario['dir'].put(f'{ESC}/periodo/', {**periodo, 'ano': '2030'}, format='json').status_code == 400
    r = cenario['dir'].put(f'{ESC}/periodo/', {**periodo, 'ano': '2027'}, format='json')
    assert r.status_code == 200 and r.data['data']['ano'] == '2027' and r.data['data']['anos'] == ['2026', '2027']
    oferta = cenario['anon'].get(f'{PUB}/escolas/{cenario["a"].id}/oferta/').data['data']
    assert oferta['ano_letivo'] == '2027'
    assert _inscrever(cenario).status_code == 201
    assert PedidoInscricao.objects.get().ano_letivo == '2027'
    lista = cenario['secr'].get(f'{ESC}/').data['data']
    assert lista['ano_letivo'] == '2027' and lista['total'] == 1 and lista['anos'] == ['2027', '2026']
    assert cenario['secr'].get(f'{ESC}/?ano=2026').data['data']['total'] == 0

    # depois de o ano activo passar, o ano guardado continua válido e um ano já passado deixa de valer
    Escola.objects.filter(pk=cenario['a'].pk).update(ano_letivo_ativo='2027')
    assert Escola.objects.get(pk=cenario['a'].pk).ano_das_inscricoes == '2027'
    Escola.objects.filter(pk=cenario['a'].pk).update(ano_letivo_ativo='2028')
    assert Escola.objects.get(pk=cenario['a'].pk).ano_das_inscricoes == '2028'


@pytest.mark.django_db
def test_quem_so_entra_no_ano_seguinte_nao_ganha_matricula_no_actual(cenario):
    from apps.percurso import motor
    aluno = Aluno.objects.create(escola=cenario['a'], nome='Futuro', genero='M', data_nascimento='2012-01-01',
                                 ano_ingresso='2027', classe='8ª Classe')
    assert motor.matricula_do_ano(cenario['a'], aluno, '2026') is None


@pytest.mark.django_db
def test_boletim_com_o_estado_do_pagamento(cenario):
    from apps.alunos.boletim_inscricao import nota_do_pagamento
    referencia = _inscrever(cenario).data['data']['referencia']
    cred = {'referencia': referencia, 'data_nascimento': '2012-05-06'}
    r = cenario['anon'].post(f'{PUB}/inscricao-boletim/', cred, format='json')
    assert r.status_code == 200 and r.content[:4] == b'%PDF' and referencia in r['Content-Disposition']
    errado = {**cred, 'data_nascimento': '2012-05-07'}
    assert cenario['anon'].post(f'{PUB}/inscricao-boletim/', errado, format='json').status_code == 404

    Escola.objects.filter(pk=cenario['a'].pk).update(usar_emblema_nacional=False)
    r = cenario['anon'].post(f'{PUB}/inscricao-boletim/', cred, format='json')
    assert r.status_code == 409 and 'Secretaria' in r.data['message']

    pedido = PedidoInscricao.objects.get()
    assert nota_do_pagamento(pedido, pedido.valor_taxa, 0)[0] == 'PAGAMENTO POR EFECTUAR'
    pedido.pagamento_metodo, pedido.pagamento_referencia = 'MPESA', 'TX1'
    assert nota_do_pagamento(pedido, pedido.valor_taxa, 0)[0] == 'PAGAMENTO COMUNICADO, POR CONFIRMAR'
    pedido.pagamento_confirmado_em, pedido.pagamento_data = timezone.now(), timezone.localdate()
    titulo, texto, _ = nota_do_pagamento(pedido, pedido.valor_taxa, 0)
    assert titulo == 'PAGAMENTO CONFIRMADO' and '150,00 MZN' in texto and 'TX1' in texto


@pytest.mark.django_db
class TestPortalPublico:
    def test_escolas_e_oferta(self, cenario):
        escolas = cenario['anon'].get(f'{PUB}/escolas/').data['data']
        assert [(e['nome'], e['situacao']) for e in escolas] == [('Escola A Teste', 'ABERTA')]
        oferta = cenario['anon'].get(f'{PUB}/escolas/{cenario["a"].id}/oferta/').data['data']
        assert oferta['classes'] == [{'nome': '8ª Classe', 'areas': []}] and oferta['taxa'] == '150.00'
        assert oferta['pagamento']['formas_online'] == ['MPESA']
        assert cenario['anon'].get(f'{PUB}/escolas/{cenario["b"].id}/oferta/').status_code == 404

    def test_prazo_terminado(self, cenario):
        Escola.objects.filter(pk=cenario['a'].pk).update(inscricoes_fim=timezone.now() - datetime.timedelta(minutes=1))
        assert cenario['anon'].get(f'{PUB}/escolas/').data['data'][0]['situacao'] == 'EXPIRADA'
        for r in (cenario['anon'].get(f'{PUB}/escolas/{cenario["a"].id}/oferta/'), _inscrever(cenario)):
            assert r.status_code == 400 and r.data['message'] == 'O período de inscrições expirou'
        assert not PedidoInscricao.objects.exists()

    def test_validacoes_e_duplicados(self, cenario):
        for errado in ({'numero_documento': '123'}, {'contato_responsavel': 'abc'}, {'nome': 'Ana 2'},
                       {'data_nascimento': '2025-01-01'}, {'nuit': '12a'}, {'classe': '12ª Classe'},
                       {'forma_pagamento': 'ONLINE', 'pagamento_metodo': 'EMOLA'}):
            assert _inscrever(cenario, **errado).status_code == 400, errado
        assert _inscrever(cenario, site='robô').status_code == 201 and not PedidoInscricao.objects.exists()
        r = _inscrever(cenario)
        assert r.status_code == 201
        p = PedidoInscricao.objects.get()
        assert p.referencia == r.data['data']['referencia'] and p.contato_responsavel == '+258841234567'
        assert not Aluno.objects.exists()                      # um pedido não é um aluno
        assert _inscrever(cenario).status_code == 400          # mesmo documento por decidir

    def test_estado_nao_revela_codigo(self, cenario):
        ref = _inscrever(cenario).data['data']['referencia']
        url = f'{PUB}/inscricao-estado/'
        r = cenario['anon'].post(url, {'referencia': ref, 'data_nascimento': '2012-05-06'}, format='json')
        assert r.data['data']['estado'] == 'PENDENTE'
        assert not {'matricula', 'codigo_acesso'} & set(r.data['data'])
        for dados in ({'referencia': ref, 'data_nascimento': '2012-05-07'},
                      {'referencia': ref, 'data_nascimento': '2012-02-31'}, {}):
            assert cenario['anon'].post(url, dados, format='json').status_code == 404


@pytest.mark.django_db
class TestDecisaoNaEscola:
    def test_so_com_pagamento_confirmado(self, cenario):
        ref = _inscrever(cenario, forma_pagamento='ONLINE').data['data']['referencia']
        r = cenario['anon'].post(f'{PUB}/inscricao-pagamento/', {
            'referencia': ref, 'data_nascimento': '2012-05-06', 'pagamento_metodo': 'MPESA',
            'pagamento_referencia': 'ABC123'}, format='json')
        assert r.status_code == 200, r.data
        p = PedidoInscricao.objects.get()
        url = f'{ESC}/{p.id}'

        assert cenario['secr'].post(f'{url}/aprovar/', {}, format='json').status_code == 400   # sem pagamento
        assert cenario['secr'].post(f'{url}/pagamento/', {'metodo': 'MPESA'}, format='json').status_code == 403
        assert cenario['fin'].post(f'{url}/pagamento/', {'metodo': 'MPESA'}, format='json').status_code == 200
        assert cenario['fin'].post(f'{url}/aprovar/', {}, format='json').status_code == 403
        assert cenario['secr'].post(f'{url}/rejeitar/', {'motivo': 'x'}, format='json').status_code == 409

        turmas = cenario['secr'].get(f'{url}/turmas/').data['data']
        assert [(t['nome'], t['vagas']) for t in turmas] == [('8A', 1)]
        r = cenario['secr'].post(f'{url}/aprovar/', {'turma_id': str(cenario['turma'].id)}, format='json')
        assert r.status_code == 200, r.data
        aluno = Aluno.objects.get()
        assert aluno.turma_id == cenario['turma'].id and aluno.escola_id == cenario['a'].id
        pag = Pagamento.objects.get()
        assert (pag.status, pag.mes_referencia, int(pag.valor_pago)) == ('PAGO', 'MATRIC-2026', 150)
        assert pag.recibo_numero == r.data['data']['recibo_numero']
        assert Usuario.objects.filter(aluno_id=aluno.id, role='ALUNO').exists()
        assert cenario['secr'].post(f'{url}/aprovar/', {}, format='json').status_code == 409

    def test_turma_cheia_nao_recebe(self, cenario):
        Aluno.objects.create(escola=cenario['a'], turma=cenario['turma'], matricula='IN-1', nome='Ocupante Teste',
                             genero='M', data_nascimento='2012-01-01')
        _inscrever(cenario)
        url = f'{ESC}/{PedidoInscricao.objects.get().id}'
        assert cenario['dir'].post(f'{url}/pagamento/', {'metodo': 'NUMERARIO'}, format='json').status_code == 200
        r = cenario['secr'].post(f'{url}/aprovar/', {'turma_id': str(cenario['turma'].id)}, format='json')
        assert r.status_code == 400 and 'cheia' in r.data['message']
        assert not Pagamento.objects.exists() and PedidoInscricao.objects.get().estado == 'PENDENTE'

    def test_isolamento_e_perfis(self, cenario):
        _inscrever(cenario)
        url = f'{ESC}/{PedidoInscricao.objects.get().id}'
        assert cenario['secr'].get(f'{ESC}/').data['data']['total'] == 1
        assert cenario['outra'].get(f'{ESC}/').data['data']['total'] == 0
        assert cenario['outra'].post(f'{url}/aprovar/', {}, format='json').status_code == 404
        assert cenario['outra'].post(f'{url}/rejeitar/', {'motivo': 'x'}, format='json').status_code == 404
        assert cenario['prof'].get(f'{ESC}/').status_code == 403
        assert cenario['anon'].get(f'{ESC}/').status_code == 401
        assert cenario['secr'].post(f'{url}/rejeitar/', {}, format='json').status_code == 400
        assert cenario['secr'].post(f'{url}/rejeitar/', {'motivo': 'Sem vaga'}, format='json').status_code == 200

    def test_periodo_so_da_direccao(self, cenario):
        url = f'{ESC}/periodo/'
        dados = {'abertas': True, 'inicio': '2026-01-01', 'fim': '2026-02-01', 'taxa': '200'}
        assert cenario['secr'].put(url, dados, format='json').status_code == 403
        assert cenario['dir'].put(url, {**dados, 'taxa': '0'}, format='json').status_code == 400
        assert cenario['dir'].put(url, {**dados, 'fim': '2025-01-01'}, format='json').status_code == 400
        r = cenario['dir'].put(url, dados, format='json')
        assert r.status_code == 200 and r.data['data']['taxa'] == '200.00', r.data

    def test_multa_automatica_pela_data_do_pagamento(self, cenario):
        hoje = timezone.localdate()
        ontem, amanha = hoje - datetime.timedelta(days=1), hoje + datetime.timedelta(days=1)
        url = f'{ESC}/periodo/'
        dados = {'abertas': True, 'inicio': str(ontem), 'fim': str(amanha), 'taxa': '200'}
        repetida = [{'a_partir_de': str(ontem), 'percentagem': '10'}] * 2
        assert cenario['dir'].put(url, {**dados, 'multas': repetida}, format='json').status_code == 400
        multas = [{'a_partir_de': str(amanha), 'percentagem': '25'}, {'a_partir_de': str(hoje), 'percentagem': '10'}]
        assert cenario['dir'].put(url, {**dados, 'multas': multas}, format='json').status_code == 200
        _inscrever(cenario)
        p = PedidoInscricao.objects.get()
        d = cenario['secr'].get(f'{ESC}/').data['data']['pedidos'][0]
        assert (d['a_pagar'], d['multa_percentual']) == ('220.00', '10.00')
        pagar = f'{ESC}/{p.id}/pagamento/'
        assert cenario['fin'].post(pagar, {'metodo': 'NUMERARIO', 'data': str(amanha)}, format='json').status_code == 400
        # pago ontem, antes do primeiro escalão: sem multa, mesmo que se confirme hoje
        r = cenario['fin'].post(pagar, {'metodo': 'NUMERARIO', 'data': str(ontem)}, format='json')
        assert r.data['data']['a_pagar'] == '200.00', r.data
        cenario['fin'].post(pagar, {'anular': True}, format='json')
        cenario['fin'].post(pagar, {'metodo': 'NUMERARIO'}, format='json')
        assert cenario['secr'].post(f'{ESC}/{p.id}/aprovar/', {}, format='json').status_code == 200
        assert str(Pagamento.objects.get().valor_pago) == '220.00'
