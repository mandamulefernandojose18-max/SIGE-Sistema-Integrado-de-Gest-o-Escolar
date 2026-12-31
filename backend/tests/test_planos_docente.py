"""Docentes só de planos de aula: cadastro pelo Super Admin, acesso restrito, pacotes e geração automática."""
import io
import json

import pytest
from docx import Document
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.planos import docente, ia, regras
from apps.planos.models import PlanoDocente

URL = '/api/v1/planos-docente/'


@pytest.fixture
def sa(db):
    u = Usuario.objects.create_user(email='sa@sigeima.test', password='Senha-SA-123', role='SUPERADMIN', nome='Super Teste')
    c = APIClient()
    c.force_authenticate(u)
    return c


@pytest.fixture
def ia_simulada(monkeypatch):
    """A IA é um serviço externo: aqui só se simula a resposta, para testar o que o SIGEIMA faz com ela."""
    pedidos = []

    def resposta(nome, pedido, sistema=''):
        pedidos.append(pedido)
        momento = {'objectivos': 'Identificar', 'metodo': 'Elaboração conjunta', 'professor': 'Orienta',
                   'aluno': 'Resolvem', 'competencias': 'Raciocínio'}
        return json.dumps({
            'unidade_tematica': 'Equações', 'objectivos_gerais': 'Resolver equações.', 'meios': 'Quadro e giz',
            'pre_requisitos': 'Operações', 'objectivos_especificos': ['Um', 'Dois', 'Três'],
            'momentos': [momento] * 5, 'resumo': 'Texto.', 'desafio': 'Desafio.', 'tpc': 'Ficha.', 'gabarito': 'Respostas.',
            'nota_metodologica': 'Nota.', 'bilhete': ['a', 'b', 'c'], 'pratica': ['Um', 'Dois', 'Três', 'Quatro'],
            'problemas': ['Problema.'], 'exemplos': [{'titulo': 't', 'dados': 'd', 'resolucao': 'r', 'quotidiano': True}]})

    monkeypatch.setattr(ia, 'disponivel', lambda: True)
    monkeypatch.setattr(ia.ia_sigeima, 'provedor', lambda: 'gemini')
    monkeypatch.setattr(ia, '_openai', resposta)
    monkeypatch.setattr(docente, 'lancar', docente.gerar)      # nos testes, sem fio em segundo plano
    return pedidos


def cadastrar(sa, **extra):
    dados = {'nome': 'Amélia Cossa', 'escola': 'Escola Secundária de Teste', 'genero': 'F', 'telefone': '84 123 4567',
             **extra}
    return sa.post(URL + 'docentes/', dados, format='json')


def entrar(dados):
    c = APIClient()
    r = c.post('/api/v1/auth/login', {'email': dados['codigo'], 'password': dados['senha_inicial']}, format='json')
    assert r.status_code == 200, r.data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


def pedido(**extra):
    return {'disciplina': 'Matemática', 'classe': '10.ª Classe', 'tipo_aula': 'NOVA', 'tema': 'Equações do 1.º grau',
            'turmas': '(1, 3, 4 e 6)', **extra}


def dar_planos(sa, docente_id, n=2):
    r = sa.post(URL + 'pagamentos/', {'docente_id': docente_id, 'n_planos': n, 'valor': '0', 'metodo': 'outro',
                                      'observacao': 'Oferta de teste'}, format='json')
    assert r.status_code == 201, r.data


class TestCadastro:
    def test_gera_credenciais_e_o_docente_entra(self, sa):
        r = cadastrar(sa)
        assert r.status_code == 201, r.data
        d = r.data['data']
        assert d['codigo'] == 'DOC.1' and d['senha_inicial'] and d['saldo'] == 0
        assert cadastrar(sa, nome='Bento Sitoe').data['data']['codigo'] == 'DOC.2'
        assert entrar(d).get(URL + 'opcoes/').status_code == 200

    def test_dados_obrigatorios_e_repetido(self, sa):
        r = cadastrar(sa, nome='Amélia', escola='', genero='', telefone='1')
        assert r.status_code == 400
        assert cadastrar(sa).status_code == 201
        assert cadastrar(sa).status_code == 400

    def test_so_o_super_admin_cadastra(self, sa):
        c = entrar(cadastrar(sa).data['data'])
        assert cadastrar(c, nome='Outro Docente').status_code == 403
        assert c.get(URL + 'docentes/').status_code == 403

    def test_conta_desactivada_nao_entra(self, sa):
        d = cadastrar(sa).data['data']
        assert sa.put(f"{URL}docentes/{d['id']}/", {'activo': False}, format='json').status_code == 200
        r = APIClient().post('/api/v1/auth/login', {'email': d['codigo'], 'password': d['senha_inicial']}, format='json')
        assert r.status_code == 401


@pytest.mark.parametrize('caminho', [
    '/api/v1/alunos/', '/api/v1/turmas/', '/api/v1/professores/', '/api/v1/notas/', '/api/v1/dashboard/sintese/',
    '/api/v1/planos-aula/opcoes/', '/api/v1/auth/usuarios/', '/api/v1/assistente/perguntar/', '/ferramentas/',
])
def test_docente_so_tem_acesso_aos_planos(sa, caminho):
    c = entrar(cadastrar(sa).data['data'])
    assert c.get(caminho).status_code == 403


class TestGeracao:
    def test_sem_saldo_nao_gera(self, sa, ia_simulada):
        c = entrar(cadastrar(sa).data['data'])
        r = c.post(URL + 'planos/', pedido(), format='json')
        assert r.status_code == 400 and 'planos disponíveis' in str(r.data)
        assert not ia_simulada

    def test_gera_com_os_dados_do_cadastro(self, sa, ia_simulada, django_capture_on_commit_callbacks):
        d = cadastrar(sa).data['data']
        dar_planos(sa, d['id'])
        c = entrar(d)
        with django_capture_on_commit_callbacks(execute=True):
            r = c.post(URL + 'planos/', pedido(duracao=45), format='json')
        assert r.status_code == 202, r.data
        plano = PlanoDocente.objects.get(pk=r.data['data']['id'])
        assert plano.estado == 'PRONTO', plano.erro
        assert sum(m['tempo'] for m in plano.dados['conteudo']['momentos']) == 45
        # nada de pessoal segue para a IA
        assert 'Amélia' not in ia_simulada[0] and 'Secundária' not in ia_simulada[0]
        doc = c.get(f"{URL}planos/{plano.id}/docx/")
        assert doc.status_code == 200
        texto = '\n'.join(cel.text for t in Document(io.BytesIO(doc.content)).tables for l in t.rows for cel in l.cells)
        for esperado in ('Amélia Cossa', 'Professora', 'Escola Secundária de Teste', 'turma(s) 1, 3, 4 e 6', '45 minutos'):
            assert esperado in texto
        assert c.get(f"{URL}planos/{plano.id}/pdf/").content.startswith(b'%PDF')
        assert c.get(URL + 'assinatura/').data['data']['saldo'] == {'comprados': 2, 'usados': 1, 'disponiveis': 1}

    def test_turmas_sao_opcionais(self, sa, ia_simulada, django_capture_on_commit_callbacks):
        d = cadastrar(sa).data['data']
        dar_planos(sa, d['id'])
        with django_capture_on_commit_callbacks(execute=True):
            r = entrar(d).post(URL + 'planos/', pedido(turmas=''), format='json')
        assert r.status_code == 202, r.data
        plano = PlanoDocente.objects.get()
        assert plano.estado == 'PRONTO' and plano.dados['cabecalho']['turmas'] == ''

    def test_falha_da_ia_nao_gasta_saldo(self, sa, ia_simulada, monkeypatch, django_capture_on_commit_callbacks):
        monkeypatch.setattr(ia, '_openai', lambda *a, **k: '{}')
        d = cadastrar(sa).data['data']
        dar_planos(sa, d['id'], 1)
        c = entrar(d)
        with django_capture_on_commit_callbacks(execute=True):
            c.post(URL + 'planos/', pedido(), format='json')
        assert PlanoDocente.objects.get().estado == 'ERRO'
        assert c.get(URL + 'assinatura/').data['data']['saldo']['disponiveis'] == 1

    def test_um_docente_nao_ve_os_planos_de_outro(self, sa, ia_simulada, django_capture_on_commit_callbacks):
        a, b = cadastrar(sa).data['data'], cadastrar(sa, nome='Bento Sitoe').data['data']
        dar_planos(sa, a['id'])
        with django_capture_on_commit_callbacks(execute=True):
            ident = entrar(a).post(URL + 'planos/', pedido(), format='json').data['data']['id']
        outro = entrar(b)
        assert outro.get(f'{URL}planos/{ident}/').status_code == 404
        assert outro.get(f'{URL}planos/{ident}/pdf/').status_code == 404
        assert outro.get(URL + 'planos/').data['data']['total'] == 0


class TestPagamentos:
    def test_pacote_envio_e_confirmacao(self, sa):
        d = cadastrar(sa).data['data']
        pacote = sa.post(URL + 'pacotes/', {'nome': 'Dez planos', 'n_planos': 10, 'preco': '250'}, format='json').data['data']
        c = entrar(d)
        corpo = {'pacote_id': pacote['id'], 'metodo': 'mpesa', 'referencia': 'ABC123XYZ', 'valor': '1'}
        r = c.post(URL + 'assinatura/', corpo, format='json')
        assert r.status_code == 201, r.data
        assert r.data['data']['valor'] == '250.00' and r.data['data']['estado'] == 'enviado'
        assert c.get(URL + 'assinatura/').data['data']['saldo']['disponiveis'] == 0
        assert c.post(URL + 'assinatura/', corpo, format='json').status_code == 400       # referência repetida
        url = f"{URL}pagamentos/{r.data['data']['id']}/confirmar/"
        assert c.post(url).status_code == 403                                             # o docente não se confirma
        assert sa.post(url).status_code == 200
        assert sa.post(url).status_code == 400                                            # só uma vez
        assert c.get(URL + 'assinatura/').data['data']['saldo']['disponiveis'] == 10

    def test_comprovativo_falso_e_recusado(self, sa):
        d = cadastrar(sa).data['data']
        pacote = sa.post(URL + 'pacotes/', {'nome': 'Um', 'n_planos': 1, 'preco': '30'}, format='json').data['data']
        r = entrar(d).post(URL + 'assinatura/', {'pacote_id': pacote['id'], 'metodo': 'emola', 'referencia': 'REF9999',
                                                 'comprovativo': 'data:image/png;base64,PGh0bWw+'}, format='json')
        assert r.status_code == 400


@pytest.mark.parametrize('duracao, minutos', [(90, [10, 20, 25, 25, 10]), (45, [5, 10, 13, 12, 5])])
def test_momentos_como_nos_planos_modelo(duracao, minutos):
    momentos = ia._como_no_modelo(ia.regras.conteudo_vazio(duracao)['momentos'])
    guardados = ia.regras.sanear_conteudo({'momentos': momentos}, duracao)['momentos']
    assert [m['tempo'] for m in guardados] == minutos
    assert [m['funcao'] for m in guardados][1:3] == ['Mediação e Assimilação'] * 2
    assert sum(minutos) == duracao


def test_equacao_em_linha_e_pedida_de_novo_e_recusada_se_persistir(ia_simulada, monkeypatch):
    pedidos = []
    certo = ia._openai

    def com_fraccao(nome, pedido, sistema=''):
        pedidos.append(json.loads(pedido))
        dados = json.loads(certo(nome, pedido, sistema))
        dados['resumo'] = 'A razão x/2 escrita em linha.'
        return json.dumps(dados)

    monkeypatch.setattr(ia, '_openai', com_fraccao)
    item = docente._atributos('Matemática')
    with pytest.raises(ia.ia_sigeima.IAIndisponivel):
        ia.redigir_docente(item, '10.ª Classe', 'Razões', 'Nova (Introdutória)', 90)
    assert len(pedidos) == 3 and 'fracção em linha' in pedidos[1]['corrigir'][0]


def test_maximo_de_paginas_chega_a_ia_e_pede_para_encurtar(ia_simulada):
    item = docente._atributos('Matemática')
    ia.redigir_docente(item, '10.ª Classe', 'Razões', 'Nova (Introdutória)', 90, 1)
    pedidos = [json.loads(p) for p in ia_simulada]
    assert [p['max_paginas'] for p in pedidos] == [1, 1, 1] and 'páginas' in pedidos[1]['corrigir'][0]


def test_catalogo_e_validacao_da_provincia_e_distrito(sa):
    r = sa.get('/api/v1/planos-docente/catalogo/')
    assert 'Inhambane' in r.data['data']['provincias']
    assert 'Morrumbene' in r.data['data']['distritos']['Inhambane']
    assert r.data['data']['escolas'] == []
    r = cadastrar(sa, provincia='Inhambane', distrito='Beira')
    assert r.status_code == 400
    assert cadastrar(sa, provincia='Inhambane', distrito='Morrumbene').status_code == 201


def test_resposta_da_ia_fora_do_formato_e_arrumada():
    dados = ia._arrumar({'tpc': ['1. Resolve $x=1$.', '2. Resolve $x=2$.'], 'gabarito': {'a': '## Resolução de P1'},
                         'pratica': ['P1. Resolve.', 'Exercício 2: Calcula.', '2,5 kg de arroz custam quanto?'],
                         'problemas': ['Pr1. (Mercado) Uma comerciante.']})
    assert dados['tpc'] == '1. Resolve $x=1$.\n2. Resolve $x=2$.'
    assert dados['gabarito'] == '## Resolução de P1'
    assert dados['pratica'] == ['Resolve.', 'Calcula.', '2,5 kg de arroz custam quanto?']
    assert dados['problemas'] == ['(Mercado) Uma comerciante.']


def test_primeiro_acesso_obriga_a_trocar_a_senha(sa, settings):
    d = cadastrar(sa).data['data']
    settings.EXIGIR_TROCA_PRIMEIRO_ACESSO = True
    r = entrar(d).get(URL + 'opcoes/')
    assert r.status_code == 403 and r.json()['codigo'] == 'PRIMEIRO_ACESSO'


@pytest.mark.parametrize('latex, simbolo', [(r'Q \not\equiv 0', '≢'), (r'x \not\in A', '∉'), (r'\nexists', '∄'), (r'a \gtrless 0', '≷')])
def test_negacoes_e_simbolos_nao_saem_como_palavras_nem_ao_contrario(latex, simbolo):
    from apps.escudo.services.latex_omml import latex_para_omml
    assert simbolo in latex_para_omml(latex)


def test_falha_do_servico_ao_encurtar_nao_perde_o_plano_ja_obtido(ia_simulada, monkeypatch):
    certo, chamadas = ia._openai, []

    def falha_depois(nome, pedido, sistema=''):
        chamadas.append(1)
        if len(chamadas) > 1:
            raise ia.ia_sigeima.IAIndisponivel('A IA devolveu um erro (503).')
        return certo(nome, pedido, sistema)

    monkeypatch.setattr(ia, '_openai', falha_depois)
    campos, _ = ia.redigir_docente(docente._atributos('Matemática'), '10.ª Classe', 'Razões', 'Nova (Introdutória)', 90, 1)
    assert campos['objectivos_gerais'] == 'Resolver equações.' and len(chamadas) == 2
